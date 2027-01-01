import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api/client";

export type ServerState = "checking" | "waking" | "online" | "offline";

const WAKE_RETRY_MS = 3_000;
const SLOW_THRESHOLD_MS = 3_000;
const MAX_WAIT_MS = 120_000;

export function useServerStatus() {
  const [status, setStatus] = useState<ServerState>("checking");
  const [elapsedSec, setElapsedSec] = useState(0);
  const [attemptSeed, setAttemptSeed] = useState(0);
  const timerRef = useRef<number | null>(null);
  const slowRef = useRef<number | null>(null);

  const retry = useCallback(() => {
    setElapsedSec(0);
    setStatus("checking");
    setAttemptSeed((n) => n + 1);
  }, []);

  useEffect(() => {
    let mounted = true;
    const startedAt = Date.now();

    const clearTimers = () => {
      if (timerRef.current !== null) {
        window.clearTimeout(timerRef.current);
        timerRef.current = null;
      }
      if (slowRef.current !== null) {
        window.clearTimeout(slowRef.current);
        slowRef.current = null;
      }
    };

    const probe = async () => {
      clearTimers();
      const elapsed = Date.now() - startedAt;
      if (mounted) {
        setElapsedSec(Math.floor(elapsed / 1000));
      }

      slowRef.current = window.setTimeout(() => {
        if (mounted) {
          setStatus((prev) => (prev === "online" ? prev : "waking"));
        }
      }, SLOW_THRESHOLD_MS);

      try {
        await api.health(8000);
        clearTimers();
        if (mounted) {
          setStatus("online");
        }
      } catch {
        clearTimers();
        const nowElapsed = Date.now() - startedAt;
        if (!mounted) return;
        setElapsedSec(Math.floor(nowElapsed / 1000));
        if (nowElapsed >= MAX_WAIT_MS) {
          setStatus("offline");
          return;
        }
        setStatus("waking");
        timerRef.current = window.setTimeout(() => {
          void probe();
        }, WAKE_RETRY_MS);
      }
    };

    void probe();
    return () => {
      mounted = false;
      clearTimers();
    };
  }, [attemptSeed]);

  return { status, elapsedSec, retry };
}
