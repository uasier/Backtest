export function equityTooltipLeft(
  cursorX: number,
  containerWidth: number,
  tooltipWidth = 260,
  edgeGap = 12,
  cursorGap = 16,
) {
  const rightLimit = Math.max(edgeGap, containerWidth - tooltipWidth - edgeGap);
  const preferredLeft =
    cursorX + cursorGap + tooltipWidth <= containerWidth - edgeGap
      ? cursorX + cursorGap
      : cursorX - tooltipWidth - cursorGap;
  return Math.min(Math.max(edgeGap, preferredLeft), rightLimit);
}
