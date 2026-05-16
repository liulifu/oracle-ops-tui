import {GatewayClient} from './gateway.js';

const gateway = new GatewayClient();
try {
  const snapshot = await gateway.snapshot();
  console.log(`target=${snapshot.target}`);
  console.log(`container=${snapshot.container_name} instance=${snapshot.instance_name}`);
  console.log(`tablespaces=${snapshot.tablespaces.length} activity=${snapshot.activity.length} locks=${snapshot.locks.length} logs=${snapshot.logs.length}`);
  console.log(snapshot.server_version.split(',')[0]);
} finally {
  gateway.close();
}
