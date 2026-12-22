import { useEffect, useRef, useState } from "react";
import {
  AmbientLight,
  type BufferGeometry,
  DirectionalLight,
  EdgesGeometry,
  Group,
  LineBasicMaterial,
  LineSegments,
  Mesh,
  MeshStandardMaterial,
  PerspectiveCamera,
  Scene,
  WebGLRenderer,
} from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { STLLoader } from "three/addons/loaders/STLLoader.js";
import { useTranslation } from "react-i18next";

/** Tilt of the first view, away from looking straight down */
const TILT = (35 * Math.PI) / 180;

interface Viewer {
  show(geometry: BufferGeometry): void;
  turnOver(printed: boolean): void;
  resetView(): void;
  dispose(): void;
}

function createViewer(container: HTMLElement): Viewer {
  const renderer = new WebGLRenderer({ antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  container.append(renderer.domElement);

  const scene = new Scene();
  const camera = new PerspectiveCamera(35, 1, 1, 10_000);
  camera.up.set(0, 0, 1);
  scene.add(camera, new AmbientLight("white", 1.1));
  const light = new DirectionalLight("white", 2.4);
  light.position.set(-0.6, 0.8, 1); // moves with the camera
  camera.add(light);

  const material = new MeshStandardMaterial({ color: "#5b8def", roughness: 0.75 });
  const lines = new LineBasicMaterial({ color: "#1b3a75" });
  const mesh = new Mesh<BufferGeometry>(undefined, material);
  const edges = new LineSegments<BufferGeometry>(undefined, lines);
  const model = new Group().add(mesh, edges);
  scene.add(model);

  const render = () => renderer.render(scene, camera);
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.addEventListener("change", render);

  let radius = 0;
  function resetView() {
    if (!radius) return;
    const half = (camera.fov * Math.PI) / 360;
    const narrow = Math.min(1, camera.aspect);
    const away = (1.1 * radius) / Math.sin(Math.atan(Math.tan(half) * narrow));
    camera.near = away / 100;
    camera.far = away * 20;
    camera.updateProjectionMatrix();
    controls.target.set(0, 0, 0);
    controls.maxDistance = away * 5;
    camera.position.set(0, -away * Math.sin(TILT), away * Math.cos(TILT));
    controls.update();
    render();
  }

  let sized = false;
  const observer = new ResizeObserver(() => {
    const { clientWidth: width, clientHeight: height } = container;
    if (!width || !height) return;
    renderer.setSize(width, height);
    camera.aspect = width / height;
    camera.updateProjectionMatrix();
    if (sized) render();
    else resetView();
    sized = true;
  });
  observer.observe(container);

  return {
    show(geometry) {
      const first = radius === 0;
      geometry.center();
      geometry.computeBoundingSphere();
      radius = geometry.boundingSphere?.radius ?? 0;
      mesh.geometry.dispose();
      edges.geometry.dispose();
      mesh.geometry = geometry;
      edges.geometry = new EdgesGeometry(geometry, 30);
      if (first) resetView();
      else render();
    },
    turnOver(printed) {
      // The file is in print position. Turned over sideways it is as used, blade down, and
      // from above it matches the drawing.
      model.rotation.y = printed ? 0 : Math.PI;
      render();
    },
    resetView,
    dispose() {
      observer.disconnect();
      controls.dispose();
      mesh.geometry.dispose();
      edges.geometry.dispose();
      material.dispose();
      lines.dispose();
      renderer.dispose();
      renderer.domElement.remove();
    },
  };
}

function decode(base64: string): ArrayBuffer {
  return Uint8Array.from(atob(base64), (character) => character.charCodeAt(0)).buffer;
}

/** Shows a binary STL, given as base64. */
export default function ModelView({ stl }: { stl: string | null }) {
  const { t } = useTranslation();
  const container = useRef<HTMLDivElement>(null);
  const viewer = useRef<Viewer | null>(null);
  const [printed, setPrinted] = useState(false);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    try {
      viewer.current = createViewer(container.current!);
    } catch {
      setFailed(true); // no WebGL
      return;
    }
    return () => {
      viewer.current?.dispose();
      viewer.current = null;
    };
  }, []);
  useEffect(() => {
    if (stl) viewer.current?.show(new STLLoader().parse(decode(stl)));
  }, [stl]);
  useEffect(() => viewer.current?.turnOver(printed), [printed]);

  return (
    <>
      <div
        ref={container}
        className="model"
        role="img"
        aria-label={t(printed ? "model.labelPrinted" : "model.labelUsed")}
      />
      {failed && <p className="busy">{t("model.unsupported")}</p>}
      <div className="view-buttons">
        <button aria-pressed={!printed} onClick={() => setPrinted(false)}>
          {t("model.used")}
        </button>
        <button aria-pressed={printed} onClick={() => setPrinted(true)}>
          {t("model.printed")}
        </button>
        <button onClick={() => viewer.current?.resetView()}>{t("model.resetView")}</button>
      </div>
    </>
  );
}
