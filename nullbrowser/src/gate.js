const LIMIT_MS = 60000;

function createGate(clock = Date.now, limitMs = LIMIT_MS) {
  let since = 0;
  const gate = {
    arm() {
      since = clock();
    },
    disarm() {
      since = 0;
    },
    armed() {
      if (since === 0) return false;
      if (clock() - since > limitMs) {
        since = 0;
        return false;
      }
      return true;
    },
    toggle() {
      if (gate.armed()) {
        gate.disarm();
        return false;
      }
      gate.arm();
      return true;
    },
    use() {
      const on = gate.armed();
      since = 0;
      return on;
    },
  };
  return gate;
}

module.exports = { LIMIT_MS, createGate };
