import type { CSSProperties } from "react";

export interface CantirLogoProps {
  /** Render the full emblem + wordmark lockup or the standalone cantilever mark. */
  variant?: "lockup" | "mark";
  /** Emblem height in CSS pixels. Width scales proportionally at the exact 60:32 (1.875) architectural ratio. */
  size?: number;
  /** Surface theme: "dark" for obsidian workbench headers, "light" for print/export cards. */
  theme?: "dark" | "light";
  /** Optional additional CSS class name. */
  className?: string;
  /** Accessible label override. Defaults to "Cantir". */
  ariaLabel?: string;
}

const MARK_VIEWBOX_WIDTH = 60;
const MARK_VIEWBOX_HEIGHT = 32;
const MARK_ASPECT_RATIO = MARK_VIEWBOX_WIDTH / MARK_VIEWBOX_HEIGHT;

const PALETTE = {
  dark: {
    beam: "#F8FAFC",
    contractLine: "#22D3EE",
    wordmark: "#F8FAFC",
  },
  light: {
    beam: "#0F172A",
    contractLine: "#0891B2",
    wordmark: "#0F172A",
  },
} as const;

export function CantirLogo({
  variant = "lockup",
  size = 24,
  theme = "dark",
  className,
  ariaLabel,
}: CantirLogoProps) {
  const safeSize = Number.isFinite(size) && size > 0 ? size : 24;
  const markWidth = Number((safeSize * MARK_ASPECT_RATIO).toFixed(2));
  const colors = PALETTE[theme];
  const label = ariaLabel ?? "Cantir";

  const emblem = (
    <svg
      className="cantir-logo__emblem"
      width={markWidth}
      height={safeSize}
      viewBox={`0 0 ${MARK_VIEWBOX_WIDTH} ${MARK_VIEWBOX_HEIGHT}`}
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      role={variant === "mark" ? "img" : undefined}
      aria-label={variant === "mark" ? label : undefined}
      aria-hidden={variant === "lockup" ? true : undefined}
      focusable="false"
    >
      {variant === "mark" ? <title>{label}</title> : null}
      {/* Left-bottom architectural L cantilever beam */}
      <path d="M0 8H8V24H44V32H0Z" fill={colors.beam} />
      {/* Right-top 180-degree symmetric inverted cantilever beam */}
      <path d="M16 0H60V24H52V8H16Z" fill={colors.beam} />
      {/* Suspended central electric cyan cross-BU contract boundary line */}
      <rect x="16" y="15" width="28" height="2" fill={colors.contractLine} />
    </svg>
  );

  const rootClasses = [
    "cantir-logo",
    `cantir-logo--${variant}`,
    `cantir-logo--${theme}`,
    className,
  ]
    .filter(Boolean)
    .join(" ");

  if (variant === "mark") {
    return <span className={rootClasses}>{emblem}</span>;
  }

  const gapPx = Number((safeSize * 0.48).toFixed(2));
  const wordmarkStyle: CSSProperties = {
    color: colors.wordmark,
    fontSize: `${Number((safeSize * 1.16).toFixed(2))}px`,
  };

  return (
    <span
      className={rootClasses}
      style={{ gap: `${gapPx}px` }}
      aria-label={ariaLabel}
    >
      {emblem}
      <span className="cantir-logo__wordmark" style={wordmarkStyle}>
        Cantir
      </span>
    </span>
  );
}

export default CantirLogo;
