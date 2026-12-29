import React from "react";

interface SkeletonCardProps {
  title?: string;
  lines?: number;
  height?: number;
}

/**
 * Shimmer skeleton placeholder for loading panels to avoid layout shift (CLS).
 */
export function SkeletonCard({ title, lines = 3, height }: SkeletonCardProps) {
  return (
    <div className="skeleton-card" aria-busy="true" aria-label={title || "Loading panel"}>
      {title && <div className="skeleton-title-label">{title}</div>}
      {height ? (
        <div className="skeleton-block" style={{ height: `${height}px` }} />
      ) : (
        Array.from({ length: lines }).map((_, idx) => (
          <div
            key={idx}
            className="skeleton-line"
            style={{ width: idx === lines - 1 ? "68%" : `${96 - idx * 8}%` }}
          />
        ))
      )}
    </div>
  );
}
