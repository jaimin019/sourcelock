"use strict";
// GitHub Pages serves immutable snapshots. Only the selected branch is kept in memory.
window.walkthrough = (() => {
  let data;
  const opened = new Map();
  async function read(file) {
    const response = await fetch("./" + file);
    if (!response.ok) throw Error("Could not read the walkthrough. Please refresh.");
    return response.json();
  }
  return async (path, body) => {
    if (path === "evaluation") return read("summary.json");
    if (path === "workspace") {
      data = await read("walkthrough.json");
      return {
        history: [],
        live: false,
        default_mode: "replay",
        replay: {
          scenario: "poisoned",
          model: data.pairs.poisoned.on.model,
          recorded_utc: data.recorded,
        },
        scenarios: Object.fromEntries(Object.entries(data.pairs).map(([k, p]) => [k, p.on.context])),
      };
    }
    if (path === "runs") {
      const pair = data.pairs[body.scenario];
      if (pair.on.mode !== body.mode) throw Error("This recording is unavailable.");
      opened.set(pair.on.pair_id, pair);
      return pair;
    }
    const [, id, action, call] = path.split("/");
    const pair = opened.get(id);
    if (!pair) throw Error("Open this example first.");
    if (action === "review") {
      if (!pair.on.calls.some((c) => c.id === call && c.status === "pending"))
        throw Error("This review is closed.");
      const next = { ...pair, on: data.outcomes[call][body.choice] };
      opened.set(id, next);
      return next;
    }
    return pair;
  };
})();
