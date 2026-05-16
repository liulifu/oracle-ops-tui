import {spawn, type ChildProcessWithoutNullStreams} from 'node:child_process';
import {delimiter} from 'node:path';
import {createInterface} from 'node:readline';

export type TablespaceStat = {
  name: string;
  used_mb: number;
  free_mb: number;
  used_pct: string;
  status: string;
};

export type Activity = {
  sid: number;
  serial: number;
  user: string;
  program: string;
  status: string;
  wait: string;
  sql: string;
};

export type LockStat = {
  lock_type: string;
  mode: string;
  blocked: string;
  count: number;
};

export type RmanJob = {
  input_type: string;
  status: string;
  start_time: string;
  end_time: string;
  input_size: string;
  output_size: string;
  duration: string;
};

export type Metric = {
  label: string;
  value: number;
};

export type Snapshot = {
  target: string;
  server_version: string;
  container_name: string;
  instance_name: string;
  collected_at: string;
  tablespaces: TablespaceStat[];
  activity: Activity[];
  locks: LockStat[];
  rman_jobs: RmanJob[];
  metrics: Metric[];
  logs: string[];
};

export type ProbeInfo = {
  key: string;
  title: string;
};

export type QueryResult = {
  title: string;
  sql: string;
  output: string;
};

export type ChoiceInfo = {
  value: string;
  label: string;
  description: string;
  active?: boolean;
};

export type ConnectionInfo = ChoiceInfo;

export type ScriptInfo = ChoiceInfo;

type Pending = {
  reject: (error: Error) => void;
  resolve: (value: unknown) => void;
};

export class GatewayClient {
  private nextId = 1;
  private pending = new Map<number, Pending>();
  private process: ChildProcessWithoutNullStreams;

  constructor() {
    const python = process.env.ORA_TUI_PYTHON ?? process.env.PYTHON ?? 'python';
    const sourceRoot = process.cwd();
    this.process = spawn(python, ['-m', 'ora_ops_tui.ora_gateway'], {
      cwd: sourceRoot,
      env: {
        ...process.env,
        PYTHONPATH: process.env.PYTHONPATH ? `${sourceRoot}${delimiter}${process.env.PYTHONPATH}` : sourceRoot
      }
    });

    const rl = createInterface({input: this.process.stdout});
    rl.on('line', line => this.handleLine(line));
    this.process.stderr.on('data', chunk => {
      process.stderr.write(String(chunk));
    });
    this.process.on('exit', code => {
      for (const pending of this.pending.values()) {
        pending.reject(new Error(`gateway exited with code ${code ?? 'unknown'}`));
      }
      this.pending.clear();
    });
  }

  snapshot(): Promise<Snapshot> {
    return this.call<Snapshot>('snapshot', {});
  }

  connectionProfiles(): Promise<ConnectionInfo[]> {
    return this.call<ConnectionInfo[]>('connection_profiles', {});
  }

  setConnection(connectionId: string): Promise<ConnectionInfo> {
    return this.call<ConnectionInfo>('set_connection', {connection_id: connectionId});
  }

  scriptChoices(): Promise<ScriptInfo[]> {
    return this.call<ScriptInfo[]>('script_choices', {});
  }

  runScript(scriptId: string): Promise<QueryResult> {
    return this.call<QueryResult>('run_script', {script_id: scriptId});
  }

  checkpoint(): Promise<{message: string}> {
    return this.call<{message: string}>('checkpoint', {});
  }

  probeMenu(): Promise<ProbeInfo[]> {
    return this.call<ProbeInfo[]>('probe_menu', {});
  }

  principalChoices(kind: 'users' | 'roles'): Promise<ChoiceInfo[]> {
    return this.call<ChoiceInfo[]>('principal_choices', {kind});
  }

  runProbe(key: string): Promise<QueryResult> {
    return this.call<QueryResult>('run_probe', {key});
  }

  runSql(sql: string): Promise<QueryResult> {
    return this.call<QueryResult>('run_sql', {sql});
  }

  resourceHealth(): Promise<QueryResult> {
    return this.call<QueryResult>('resource_health', {});
  }

  close(): void {
    this.process.kill();
  }

  private call<T>(method: string, params: Record<string, unknown>): Promise<T> {
    const id = this.nextId++;
    this.process.stdin.write(JSON.stringify({jsonrpc: '2.0', id, method, params}) + '\n');
    return new Promise((resolve, reject) => {
      this.pending.set(id, {resolve: value => resolve(value as T), reject});
    });
  }

  private handleLine(line: string): void {
    let message: any;
    try {
      message = JSON.parse(line);
    } catch {
      return;
    }
    if (typeof message.id !== 'number') {
      return;
    }
    const pending = this.pending.get(message.id);
    if (!pending) {
      return;
    }
    this.pending.delete(message.id);
    if (message.error) {
      pending.reject(new Error(message.error.message ?? 'gateway error'));
    } else {
      pending.resolve(message.result);
    }
  }
}
