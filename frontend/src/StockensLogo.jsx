import React from 'react';

export default function StockensLogo({ size = 40 }) {
  const radius = Math.round(size * 0.28);
  const fontSize = Math.round(size * 0.56);

  return (
    <div
      style={{
        position: 'relative',
        width: `${size}px`,
        height: `${size}px`,
        borderRadius: `${radius}px`,
        backgroundImage: `
          linear-gradient(to right, rgba(49, 46, 129, 0.28) 1px, transparent 1px),
          linear-gradient(to bottom, rgba(49, 46, 129, 0.28) 1px, transparent 1px),
          linear-gradient(135deg, #f8fafc 0%, #cffafe 48%, #a7f3d0 100%)
        `,
        backgroundSize: '12px 12px, 12px 12px, 100% 100%',
        border: '1.5px solid rgba(255, 255, 255, 0.95)',
        boxShadow:
          '0 10px 24px -6px rgba(15, 23, 42, 0.45), inset 0 1px 0 rgba(255, 255, 255, 0.95)',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        flexShrink: 0,
        userSelect: 'none',
      }}
    >
      <span
        style={{
          fontFamily: "'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, sans-serif",
          fontWeight: 800,
          fontSize: `${fontSize}px`,
          lineHeight: 1,
          color: '#312e81',
          letterSpacing: '-0.04em',
          transform: 'translateY(-0.5px)',
        }}
      >
        S
      </span>

      {/* Crisp emerald accent dot */}
      <span
        style={{
          position: 'absolute',
          top: `${Math.round(size * 0.14)}px`,
          right: `${Math.round(size * 0.14)}px`,
          width: `${Math.max(5, Math.round(size * 0.15))}px`,
          height: `${Math.max(5, Math.round(size * 0.15))}px`,
          borderRadius: '50%',
          background: '#059669',
          boxShadow: '0 0 0 2px rgba(255, 255, 255, 0.95)',
        }}
      />
    </div>
  );
}