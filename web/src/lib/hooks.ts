import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router";

/** The width of an element, for charts drawn at their real size. */
export function useWidth<T extends HTMLElement>(initial: number) {
  const ref = useRef<T>(null);
  const [width, setWidth] = useState(initial);
  useEffect(() => {
    if (!ref.current || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(([entry]) => {
      if (entry && entry.contentRect.width > 0) setWidth(entry.contentRect.width);
    });
    observer.observe(ref.current);
    return () => observer.disconnect();
  }, []);
  return [ref, width] as const;
}

/** True once `active` has lasted for a while. */
export function useLasting(active: boolean, milliseconds: number): boolean {
  const [lasted, setLasted] = useState(false);
  useEffect(() => {
    if (!active) return;
    const timer = setTimeout(() => setLasted(true), milliseconds);
    return () => {
      clearTimeout(timer);
      setLasted(false);
    };
  }, [active, milliseconds]);
  return lasted;
}

export function useTitle(title: string | undefined) {
  useEffect(() => {
    document.title = title ? `${title} · XBRL lakehouse` : "XBRL lakehouse";
  }, [title]);
}

/** The filters live in the address, so any view can be linked to. */
export function useFilters() {
  const [params, setParams] = useSearchParams();
  const set = (changes: Record<string, string | string[] | null>) =>
    setParams(
      (current) => {
        const next = new URLSearchParams(current);
        for (const [name, value] of Object.entries(changes)) {
          next.delete(name);
          for (const item of Array.isArray(value) ? value : [value])
            if (item) next.append(name, item);
        }
        return next;
      },
      { replace: true },
    );
  return [params, set] as const;
}

/** The universe's first fiscal year; Gold has older comparative figures. */
export const FIRST_YEAR = 2019;
export const firstYear = (params: URLSearchParams) =>
  params.get("years") === "all" ? null : FIRST_YEAR;
