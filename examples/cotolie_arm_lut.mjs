/**
 * Zero-dependency browser / ES module helper for AnatomyGuard 2D Arm LUTs
 * (`arm_lut_human.json` / `arm_lut_anime.json` exported by `anatomy-guard export-lut`).
 *
 * Designed for 2D camera-driven rigs (e.g. Cotolie) to:
 *   1. Check if a 2D (upperArmDeg, forearmDeg, facing) pose is anatomically reachable.
 *   2. Query `min_out_of_plane_deg` (how far the upper arm must swing forward/back).
 *   3. Clamp an impossible forearm angle to the nearest valid angle.
 *
 * @typedef {"palm" | "back" | "edge"} HandFacing
 * @typedef {{
 *   bin_size_deg: number,
 *   allowed_forearm_ranges: Record<HandFacing, Record<string, [number, number][]>>,
 *   min_out_of_plane_deg?: Record<HandFacing, Record<string, Record<string, number>>>,
 * }} ArmLut
 */

/**
 * Normalize an angle in degrees to `[-180, 180)`.
 * @param {number} deg
 * @returns {number}
 */
export function normalizeDeg(deg) {
  let x = ((deg + 180) % 360 + 360) % 360 - 180;
  return x === -180 ? -180 : x;
}

/**
 * Convert a 2D screen vector `(dx, dy)` (screen `+X` right, `+Y` down)
 * into AnatomyGuard's side-symmetric arm angle (`0` = down, `+90` = outward, `+-180` = up).
 * @param {number} dx
 * @param {number} dy
 * @param {"left" | "right"} side
 * @returns {number}
 */
export function screenVectorToArmDeg(dx, dy, side = "right") {
  // For a character facing the camera: right arm outward is viewer-left (-dx),
  // left arm outward is viewer-right (+dx). Down is +dy.
  const uOut = side === "right" ? -dx : dx;
  const uDown = dy;
  const deg = (Math.atan2(uOut, uDown) * 180) / Math.PI;
  return deg === 0 ? 0 : deg;
}

/**
 * Quantize an angle to its LUT bin key (e.g. `94 -> "90"` when `bin_size_deg = 10`).
 * @param {number} deg
 * @param {number} step
 * @returns {string}
 */
export function toBinKey(deg, step) {
  const clamped = Math.max(-180, Math.min(180 - step, normalizeDeg(deg)));
  const bin = Math.floor(clamped / step) * step;
  return String(bin === 0 ? 0 : bin);
}

/**
 * Return `true` if `(upperArmDeg, forearmDeg, facing)` is allowed by the LUT.
 * @param {ArmLut} lut
 * @param {number} upperArmDeg
 * @param {number} forearmDeg
 * @param {HandFacing} facing
 * @param {{ maxOutOfPlaneDeg?: number }} [options]
 * @returns {boolean}
 */
export function isArmPoseAllowed(lut, upperArmDeg, forearmDeg, facing, options = {}) {
  const step = lut.bin_size_deg;
  const uKey = toBinKey(upperArmDeg, step);
  const ranges = lut.allowed_forearm_ranges?.[facing]?.[uKey];
  if (!ranges || ranges.length === 0) return false;

  const normF = normalizeDeg(forearmDeg);
  const inRange = ranges.some(([lo, hi]) => normF >= lo && normF <= hi);
  if (!inRange) return false;

  if (options.maxOutOfPlaneDeg !== undefined) {
    const outDeg = getMinOutOfPlaneDeg(lut, upperArmDeg, normF, facing);
    if (outDeg === null || outDeg > options.maxOutOfPlaneDeg) return false;
  }
  return true;
}

/**
 * Return the minimum upper-arm out-of-plane swing angle (degrees in `[0, 90]`),
 * or `null` if the cell is unreachable.
 * @param {ArmLut} lut
 * @param {number} upperArmDeg
 * @param {number} forearmDeg
 * @param {HandFacing} facing
 * @returns {number | null}
 */
export function getMinOutOfPlaneDeg(lut, upperArmDeg, forearmDeg, facing) {
  const step = lut.bin_size_deg;
  const uKey = toBinKey(upperArmDeg, step);
  const fKey = toBinKey(forearmDeg, step);
  const val = lut.min_out_of_plane_deg?.[facing]?.[uKey]?.[fKey];
  return typeof val === "number" ? val : null;
}

/**
 * Clamp `forearmDeg` to the nearest allowed angle for `(upperArmDeg, facing)`.
 * Returns `null` if no forearm angle is allowed for that `upperArmDeg` (and optional `maxOutOfPlaneDeg`).
 * @param {ArmLut} lut
 * @param {number} upperArmDeg
 * @param {number} forearmDeg
 * @param {HandFacing} facing
 * @param {{ maxOutOfPlaneDeg?: number }} [options]
 * @returns {number | null}
 */
export function clampForearmDeg(lut, upperArmDeg, forearmDeg, facing, options = {}) {
  const step = lut.bin_size_deg;
  const uKey = toBinKey(upperArmDeg, step);
  const normF = normalizeDeg(forearmDeg);

  if (options.maxOutOfPlaneDeg === undefined) {
    const ranges = lut.allowed_forearm_ranges?.[facing]?.[uKey];
    if (!ranges || ranges.length === 0) return null;

    let best = null;
    let bestDist = Infinity;
    for (const [lo, hi] of ranges) {
      const candidate = normF < lo ? lo : normF > hi ? hi : normF;
      const d = Math.abs(normalizeDeg(candidate - normF));
      if (d < bestDist) {
        bestDist = d;
        best = candidate;
      }
    }
    return best;
  }

  // When `maxOutOfPlaneDeg` is set, filter at bin granularity via `min_out_of_plane_deg`.
  const binMap = lut.min_out_of_plane_deg?.[facing]?.[uKey];
  if (!binMap) return null;

  let best = null;
  let bestDist = Infinity;
  for (const [fKey, outDeg] of Object.entries(binMap)) {
    if (outDeg > options.maxOutOfPlaneDeg) continue;
    const binLo = Number(fKey);
    const binHi = binLo + step;
    const candidate = normF < binLo ? binLo : normF > binHi ? binHi : normF;
    const d = Math.abs(normalizeDeg(candidate - normF));
    if (d < bestDist) {
      bestDist = d;
      best = candidate;
    }
  }
  return best;
}
