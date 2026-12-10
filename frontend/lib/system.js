"use client";

// System status (AI engine, email delivery). Fetched once per page load.
import { useEffect, useState } from "react";
import { api } from "./api";

let cached = null;
let pending = null;

export function useSystemStatus() {
  const [status, setStatus] = useState(cached);
  useEffect(() => {
    if (cached) return undefined;
    let alive = true;
    pending = pending || api.status().then((s) => (cached = s)).catch(() => { pending = null; return null; });
    pending.then((s) => alive && s && setStatus(s));
    return () => { alive = false; };
  }, []);
  return status;
}
