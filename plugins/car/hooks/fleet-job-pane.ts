import type { On } from 'claude-code';

type View = { active?: string; lines: string[]; request: number };
type PaneApi = {
  ui: { invalidate(event: 'ui.render'): unknown };
  process: { run(argv: string[], options: { timeoutMs: number }): Promise<{
    exitCode: number | null; stdout: string; isStdoutTruncated?: boolean;
  }> };
};
type Worker = {
  state?: string; reason?: string; job_id?: string; receipt?: { outcome?: string };
  supervision?: string; same_admitting_process?: boolean; launch_phase?: string;
};
type JobReply = {
  job_id?: string;
  journal?: {
    job?: { id?: string; action?: string | { verify?: string } };
    attempts?: Array<{
      attempt_id?: string;
      destination?: { name?: string; kind?: string; link?: string };
      outcome?: { state?: string; success?: boolean; exit_code?: number; cancelled?: boolean;
        timed_out?: boolean; test_passed?: boolean };
    }>;
    dispatch_closed?: boolean;
  };
  worker?: Worker;
};

const paneId = 'car-fleet-job';
const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const routes = new Map([
  ['thunderbolt', 'Thunderbolt'],
  ['lan', 'LAN'],
  ['parslee_relay', 'Parslee relay'],
]);

const suites = new Map([
  ['python', 'Python'], ['node', 'Node.js'], ['go', 'Go'], ['swift', 'Swift'], ['dotnet', '.NET'],
]);

function pendingWorkerLines(worker: Worker | undefined, attemptId: string, tool: string) {
  if (worker?.state === 'unavailable') {
    if (typeof worker.reason === 'string' && /^a2a peer returned HTTP (401|403)(:|$)/.test(worker.reason)) {
      return ['Worker refused access · Check CAR sign-in and pairing'];
    }
    return ['Worker receipt lookup unavailable'];
  }
  if (worker?.job_id !== attemptId || worker.receipt?.outcome !== 'pending_confirmation') return [];
  const lines = [];
  if (worker.supervision === 'unconfirmed_without_supervisor') {
    lines.push('No supervisor · Outcome unknown');
  } else if (worker.supervision === 'active' && worker.same_admitting_process !== false) {
    lines.push('Worker supervision active');
  }
  if (worker.same_admitting_process === false) lines.push('A different CAR process answered');
  if (worker.launch_phase === 'preparing') lines.push('Last checkpoint · Preparing checkout');
  if (worker.launch_phase === 'launch_committed') lines.push('Last checkpoint · ' + tool + ' launch authorized');
  return lines;
}

function statusLines(reply: JobReply, jobId: string) {
  if (reply?.job_id !== jobId || !Array.isArray(reply.journal?.attempts)) {
    return ['CAR returned an unexpected job record.'];
  }
  const job = reply.journal.job;
  if (job && job.id !== jobId) return ['CAR returned an unexpected job record.'];
  const suite = typeof job?.action === 'object' ? suites.get(job.action?.verify ?? '') : undefined;
  const cargo = job?.action === 'build' || job?.action === 'test';
  const tool = suite ?? (cargo ? 'Cargo' : 'Job');
  const lines = [];
  if (cargo || suite) lines.push('Job · ' + tool + (job?.action === 'build' ? ' build' : ' tests'));
  const attempt = reply.journal.attempts.at(-1);
  if (!attempt) {
    return [...lines, reply.journal.dispatch_closed ? 'Dispatch closed before an attempt' : 'Awaiting placement'];
  }
  const destination = attempt.destination;
  const name = typeof destination?.name === 'string'
    ? destination.name.replace(/[\p{C}\p{Zl}\p{Zp}]/gu, ' ').trim().slice(0, 80)
    : '';
  if (name) lines.push('Device · ' + name);
  const route = destination?.kind === 'local' ? 'Local' : routes.get(destination?.link ?? '');
  if (route) lines.push('Dispatch · ' + route);
  const outcome = attempt.outcome;
  switch (outcome?.state) {
    case 'awaiting_receipt':
      lines.push('Awaiting verified receipt');
      if (destination?.kind === 'worker') {
        lines.push(...pendingWorkerLines(reply.worker, attempt.attempt_id ?? jobId, tool));
      }
      break;
    case 'declined':
      lines.push('Worker declined');
      break;
    case 'fenced_before_admission':
      lines.push('Closed before admission');
      break;
    case 'completed':
      if (outcome.cancelled) lines.push('Cancelled');
      else if (outcome.timed_out) lines.push('Timed out');
      else if (job?.action === 'test' && outcome.test_passed !== true &&
               (outcome.success === true || outcome.exit_code === 3)) {
        lines.push(outcome.success === true
          ? 'Command succeeded · Test execution unverified'
          : 'Test execution unverified');
      } else if (outcome.success === true && (outcome.exit_code === 0 || !job)) {
        lines.push('Succeeded');
      } else if (outcome.success === false) {
        lines.push('Failed');
      } else {
        lines.push('Outcome unknown');
      }
      break;
    default:
      lines.push('Unknown job state');
  }
  return lines;
}

async function refresh($: PaneApi, view: View, jobId: string) {
  const reading = ++view.request;
  view.lines = ['Reading job status…'];
  $.ui.invalidate('ui.render');
  let updated;
  try {
    const result = await $.process.run(['car', 'fleet', 'job-status', jobId], { timeoutMs: 12000 });
    updated = result.exitCode === 0 && !result.isStdoutTruncated
      ? statusLines(JSON.parse(result.stdout), jobId)
      : ['Job status unavailable. Check the job ID and originating CAR daemon.'];
  } catch {
    updated = ['Job status unavailable. Check that the CAR CLI and daemon are running.'];
  }
  if (reading === view.request) {
    view.lines = updated;
    $.ui.invalidate('ui.render');
  }
  return updated;
}

export function register(on: On) {
  const view: View = { lines: [], request: 0 };

  on('session.start', async ($, event, next) => {
    await $.command.register({
      name: 'car-fleet-job',
      description: 'Show the recorded status and dispatch route of a CAR build or test',
      immediate: true,
    });
    return next(event);
  });

  on('command.run', { command: 'car-fleet-job' }, async ($, event) => {
    const jobId = event.args.trim().toLowerCase();
    if (!uuid.test(jobId)) return { text: 'Usage: /car-fleet-job <job-id>' };
    view.active = jobId;
    const reading = refresh($, view, jobId);
    const pane = await $.ui.open({ id: paneId, title: 'CAR Fleet Job', focus: true, closeOnEscape: true });
    const result = await reading;
    return pane.isPlaced ? {} : { text: result.join('\n') };
  });

  on('ui.render', { component: 'Pane' }, async ($, event, next) => {
    if (event.requestId !== paneId || !view.active) return next(event);
    const { Box, Text, Button } = $.ui.resolve(event);
    const jobId = view.active;
    return Box({
      flexDirection: 'column',
      children: [
        Text({ children: [jobId], dimColor: true }),
        ...view.lines.map((line) => Text({ children: [line] })),
        Button({
          key: 'refresh',
          label: 'Refresh',
          hotkey: 'r',
          onPress: async () => {
            if (view.active === jobId) await refresh($, view, jobId);
          },
        }),
      ],
    });
  });
}
