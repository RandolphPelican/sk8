import Svg, { Line, Polygon } from 'react-native-svg';
import { color } from './ui';

/** A guide painted over the preview: land the trick inside it and you're in frame. */
export function FilmingZone() {
  return (
    <Svg style={{ position: 'absolute', width: '100%', height: '100%' }} viewBox="0 0 100 100" preserveAspectRatio="none" pointerEvents="none">
      <Polygon points="28,54 72,54 94,74 6,74" fill="rgba(215,255,47,0.10)" stroke={color.accent} strokeWidth={0.6} />
      <Line x1={50} y1={54} x2={50} y2={74} stroke={color.accent} strokeWidth={0.3} strokeDasharray="2,2" />
    </Svg>
  );
}
