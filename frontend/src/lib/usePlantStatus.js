import { useEffect, useState } from "react";
import { getCurrentShift, getHealth } from "./api";

export const POLL_INTERVAL_MS = 10000;
// A request still running after this many ticks is dropped so the page cannot freeze.
const STALE_REQUEST_TICKS = 3;

export function usePlantStatus() {
  const [state, setState] = useState({ data: null, failed: false });

  useEffect(() => {
    let request = null;
    let ticksWaiting = 0;
    let closed = false;

    async function refresh() {
      if (request) {
        ticksWaiting += 1;
        if (ticksWaiting >= STALE_REQUEST_TICKS) request.abort();
        return;
      }
      const controller = new AbortController();
      request = controller;
      ticksWaiting = 0;
      try {
        const [health, current] = await Promise.all([
          getHealth(controller.signal),
          getCurrentShift(controller.signal),
        ]);
        if (!closed) setState({ data: { health, current }, failed: false });
      } catch {
        if (!closed) setState((previous) => ({ ...previous, failed: true }));
        controller.abort();
      } finally {
        request = null;
      }
    }

    refresh();
    const timer = setInterval(refresh, POLL_INTERVAL_MS);
    return () => {
      closed = true;
      clearInterval(timer);
      if (request) request.abort();
    };
  }, []);

  return state;
}
