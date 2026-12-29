import React, { useLayoutEffect, useRef, useState } from "react";

export interface SegmentedTabItem<T extends string> {
  id: T;
  label: React.ReactNode;
}

interface SegmentedTabsProps<T extends string> {
  items: Array<SegmentedTabItem<T>>;
  value: T;
  onChange: (value: T) => void;
  ariaLabel: string;
  syncKey?: string | boolean | null;
}

/**
 * Shared sliding-pill segmented tab strip using CSS transforms + ResizeObserver.
 */
export function SegmentedTabs<T extends string>({
  items,
  value,
  onChange,
  ariaLabel,
  syncKey,
}: SegmentedTabsProps<T>) {
  const wrapRef = useRef<HTMLDivElement | null>(null);
  const btnRefs = useRef<Record<string, HTMLButtonElement | null>>({});
  const [pill, setPill] = useState<{
    left: number;
    top: number;
    width: number;
    height: number;
    ready: boolean;
  }>({
    left: 0,
    top: 0,
    width: 0,
    height: 0,
    ready: false,
  });

  useLayoutEffect(() => {
    const updatePill = () => {
      const container = wrapRef.current;
      const activeBtn = btnRefs.current[value];
      if (!container || !activeBtn) return;
      setPill({
        left: activeBtn.offsetLeft,
        top: activeBtn.offsetTop,
        width: activeBtn.offsetWidth,
        height: activeBtn.offsetHeight,
        ready: true,
      });
    };

    updatePill();
    window.addEventListener("resize", updatePill);
    let ro: ResizeObserver | null = null;
    if (typeof ResizeObserver !== "undefined" && wrapRef.current) {
      ro = new ResizeObserver(updatePill);
      ro.observe(wrapRef.current);
    }
    return () => {
      window.removeEventListener("resize", updatePill);
      if (ro) ro.disconnect();
    };
  }, [value, syncKey, items.length]);

  return (
    <div className="trends-tab-buttons" ref={wrapRef} role="tablist" aria-label={ariaLabel}>
      {pill.ready && (
        <span
          className="trends-active-pill"
          aria-hidden="true"
          style={{
            width: `${pill.width}px`,
            height: `${pill.height}px`,
            transform: `translate3d(${pill.left}px, ${pill.top}px, 0)`,
          }}
        />
      )}

      {items.map((item) => {
        const active = item.id === value;
        return (
          <button
            key={item.id}
            ref={(el) => {
              btnRefs.current[item.id] = el;
            }}
            type="button"
            role="tab"
            aria-selected={active}
            className={`trends-subtab-btn ${active ? "active" : ""}`}
            onClick={() => onChange(item.id)}
          >
            {item.label}
          </button>
        );
      })}
    </div>
  );
}
