"use client";

// Who is signed in. Fetched once per page load and shared by every component.
import { useEffect, useState } from "react";
import { api } from "./api";

let cached = null;
let pending = null;

export function clearMe() {
  cached = null;
  pending = null;
}

export function useMe() {
  const [me, setMe] = useState(cached);
  useEffect(() => {
    if (cached) return undefined;
    let alive = true;
    pending = pending || api.me().then((m) => (cached = m)).catch(() => { pending = null; return null; });
    pending.then((m) => alive && m && setMe(m));
    return () => { alive = false; };
  }, []);
  return me;
}

export const isAdmin = (me) => me?.role === "admin";
