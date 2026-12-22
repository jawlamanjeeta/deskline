import { BoxGeometry, CapsuleGeometry, CatmullRomCurve3, Euler, SphereGeometry, TubeGeometry, Vector3 } from "three";
import type { BufferGeometry } from "three";

const glyphs = ".:+*#%@";
const inks = ["#f0a7df", "#f9d4ee", "#e4f588"];

function vertices(geometry: BufferGeometry): Vector3[] {
  const points = geometry.getAttribute("position");
  const result = Array.from({ length: points.count }, (_, index) => new Vector3().fromBufferAttribute(points, index));
  geometry.dispose();
  return result;
}

function tube(path: number[][], radius: number) {
  return vertices(new TubeGeometry(new CatmullRomCurve3(path.map(([x, y, z]) => new Vector3(x, y, z))), 65, radius, 16, false));
}

function bar(width: number, height: number, x = 0, y = 0) {
  return vertices(new BoxGeometry(width, height, .23, Math.ceil(width * 11), Math.ceil(height * 11), 4).translate(x, y, 0));
}

function handset() {
  return [
    ...tube([[-1.32, -.37, 0], [-1.17, .37, 0], [-.7, .79, 0], [0, .94, 0], [.7, .79, 0], [1.17, .37, 0], [1.32, -.37, 0]], .22),
    ...[-1, 1].flatMap((side) => vertices(new SphereGeometry(.5, 24, 20).scale(.83, 1.15, .85).rotateZ(side * .38).translate(side * 1.29, -.53, .13))),
  ];
}

function calendar() {
  return [
    ...bar(2.75, .26, 0, .98), ...bar(2.75, .13, 0, -.96),
    ...bar(.15, 1.95, -1.3), ...bar(.15, 1.95, 1.3),
    ...bar(.18, .52, -.69, 1.16), ...bar(.18, .52, .69, 1.16),
    ...tube([[-.65, -.02, .19], [-.18, -.47, .23], [.08, -.22, .23], [.72, .46, .19]], .115),
  ];
}

function waveform() {
  const heights = [.38, .78, 1.38, 2.16, 1.48, .91, .49];
  return heights.flatMap((height, index) => vertices(
    new CapsuleGeometry(.13, height - .26, 8, 14, Math.ceil(height * 12)).translate((index - 3) * .4, 0, 0),
  ));
}

export function createAsciiScene(canvas: HTMLCanvasElement) {
  const drawingContext = canvas.getContext("2d");
  if (!drawingContext) return null;
  const context = drawingContext;

  const models = [handset(), waveform(), calendar()];
  const rotation = new Euler();
  const transformed = new Vector3();
  let width = 0;
  let height = 0;
  let columns = 0;
  let rows = 0;
  let cellWidth = 0;
  let cellHeight = 0;
  let depth = new Float32Array();
  let marks = new Uint8Array();
  let colors = new Uint8Array();

  function resize() {
    width = canvas.clientWidth;
    height = canvas.clientHeight;
    const ratio = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.round(width * ratio);
    canvas.height = Math.round(height * ratio);
    context.setTransform(ratio, 0, 0, ratio, 0, 0);
    columns = Math.max(1, Math.floor(width / (width < 400 ? 4.2 : 5.8)));
    rows = Math.max(1, Math.floor(height / (width < 400 ? 6.3 : 8.1)));
    cellWidth = width / columns;
    cellHeight = height / rows;
    depth = new Float32Array(columns * rows);
    marks = new Uint8Array(depth.length);
    colors = new Uint8Array(depth.length);
  }

  function draw(seconds: number, pointer: { x: number; y: number }) {
    if (!width || !height) return;
    depth.fill(-Infinity);
    marks.fill(0);
    const orbit = seconds * .55;
    models.forEach((points, index) => {
      const phaseOffset = index * Math.PI * 2 / models.length;
      const drift = orbit + phaseOffset;
      const scale = index === 0 ? Math.min(width / 5.4, height / 3.1) : Math.min(width / 7.8, height / 4.8);
      const centerX = width * ([.40, .76, .70][index] + Math.cos(drift) * .035 + pointer.x * [.06, .025, .04][index]);
      const centerY = height * ([.50, .25, .76][index] + Math.sin(drift) * .048 + pointer.y * [.06, .025, .04][index]);
      const layer = [.58, -.48, -.12][index] + Math.sin(drift) * .33;
      const phase = seconds * .78 + index * .7;
      rotation.set(.22 + Math.sin(phase) * .36 + pointer.y * .35, Math.cos(phase) * .86 + pointer.x * .48, index === 0 ? -.52 : .12);
      for (const point of points) {
        transformed.copy(point);
        if (index === 1) transformed.y *= .86 + Math.cos(seconds * 4 + point.x * 3) * .17;
        transformed.applyEuler(rotation);
        transformed.z += layer;
        const perspective = 4.8 / (4.8 - transformed.z);
        const x = Math.floor((centerX + transformed.x * scale * perspective) / cellWidth);
        const y = Math.floor((centerY - transformed.y * scale * perspective) / cellHeight);
        if (x < 0 || x >= columns || y < 0 || y >= rows) continue;
        const cell = y * columns + x;
        if (transformed.z <= depth[cell]) continue;
        depth[cell] = transformed.z;
        const light = .64 + transformed.z * .28 + transformed.y * .08;
        marks[cell] = 1 + Math.max(0, Math.min(glyphs.length - 1, Math.floor(light * glyphs.length)));
        colors[cell] = index;
      }
    });

    context.clearRect(0, 0, width, height);
    context.font = `${cellHeight * .99}px "IBM Plex Mono", monospace`;
    context.textBaseline = "top";
    for (let index = 0; index < marks.length; index++) {
      if (!marks[index]) continue;
      context.fillStyle = inks[colors[index]];
      context.fillText(glyphs[marks[index] - 1], index % columns * cellWidth, Math.floor(index / columns) * cellHeight);
    }
  }

  return { draw, resize };
}
