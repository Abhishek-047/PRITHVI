import React, { useEffect, useRef } from "react";
import * as maplibregl from "maplibre-gl";

export interface MapLayerSpec {
  id: string;
  tile_url?: string;
  visible?: boolean;
}

export interface MapPanelProps {
  bbox?: [number, number, number, number];
  layers?: MapLayerSpec[];
  drawMode?: boolean;
  onBboxDrawn?: (bbox: [number, number, number, number]) => void;
  onMapReady?: (getBbox: () => [number, number, number, number]) => void;
}

const DARK_ANALYST_STYLE: maplibregl.StyleSpecification = {
  version: 8,
  sources: {
    osm_dark: {
      type: "raster",
      tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
      tileSize: 256,
      attribution: "© OpenStreetMap contributors",
    },
  },
  layers: [
    {
      id: "osm-dark-tiles",
      type: "raster",
      source: "osm_dark",
      minzoom: 0,
      maxzoom: 19,
      paint: {
        "raster-saturation": -0.75,
        "raster-brightness-max": 0.45,
        "raster-contrast": 0.15,
      },
    },
  ],
};

export const MapPanel: React.FC<MapPanelProps> = ({
  bbox,
  layers = [],
  drawMode = false,
  onBboxDrawn,
  onMapReady,
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const drawStartRef = useRef<[number, number] | null>(null);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;
    const map = new maplibregl.Map({
      container: containerRef.current,
      style: DARK_ANALYST_STYLE,
      center: bbox ? [(bbox[0] + bbox[2]) / 2, (bbox[1] + bbox[3]) / 2] : [78.9, 22.5],
      zoom: bbox ? 8 : 4,
      pitch: 45,
      bearing: -12,
    });
    mapRef.current = map;
    // Expose MapLibre Map instance
    (window as any).__prithviMap = map;
    onMapReady?.(() => {
      const b = map.getBounds();
      return [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()];
    });
    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, [onMapReady]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    if (drawMode) {
      map.dragPan.disable();
      map.getCanvas().style.cursor = "crosshair";
    } else {
      map.dragPan.enable();
      map.getCanvas().style.cursor = "";
    }
    const onDown = (e: maplibregl.MapMouseEvent) => {
      if (!drawMode) return;
      drawStartRef.current = [e.lngLat.lng, e.lngLat.lat];
    };
    const onUp = (e: maplibregl.MapMouseEvent) => {
      if (!drawMode || !drawStartRef.current) return;
      const [x1, y1] = drawStartRef.current;
      const x2 = e.lngLat.lng;
      const y2 = e.lngLat.lat;
      drawStartRef.current = null;
      const minX = Math.min(x1, x2);
      const maxX = Math.max(x1, x2);
      const minY = Math.min(y1, y2);
      const maxY = Math.max(y1, y2);
      if (Math.abs(maxX - minX) > 0.001 && Math.abs(maxY - minY) > 0.001) {
        onBboxDrawn?.([minX, minY, maxX, maxY]);
      }
    };
    map.on("mousedown", onDown);
    map.on("mouseup", onUp);
    return () => {
      map.off("mousedown", onDown);
      map.off("mouseup", onUp);
    };
  }, [drawMode, onBboxDrawn]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !bbox) return;
    map.fitBounds(
      [
        [bbox[0], bbox[1]],
        [bbox[2], bbox[3]],
      ],
      { padding: { left: 364, right: 424, top: 80, bottom: 172 }, duration: 600 }
    );
  }, [bbox]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const syncLayers = () => {
      const floodLayer = layers.find((l) => l.id === "flood");
      const floodVis = floodLayer ? floodLayer.visible !== false : true;
      if (bbox) {
        const imgSrcId = "prithvi-flood-img-src";
        const imgLyrId = "prithvi-flood-img-lyr";
        const imgUrl = `${window.location.origin}/v1/regions/assam_2022/flood_overlay.png`;
        const coords: [[number, number], [number, number], [number, number], [number, number]] = [
          [bbox[0], bbox[3]],
          [bbox[2], bbox[3]],
          [bbox[2], bbox[1]],
          [bbox[0], bbox[1]],
        ];
        if (!map.getSource(imgSrcId)) {
          map.addSource(imgSrcId, { type: "image", url: imgUrl, coordinates: coords });
          map.addLayer({
            id: imgLyrId,
            type: "raster",
            source: imgSrcId,
            layout: { visibility: floodVis ? "visible" : "none" },
            paint: { "raster-opacity": floodVis ? 0.85 : 0 },
          });
        } else if (map.getLayer(imgLyrId)) {
          map.setLayoutProperty(imgLyrId, "visibility", floodVis ? "visible" : "none");
          map.setPaintProperty(imgLyrId, "raster-opacity", floodVis ? 0.85 : 0);
        }
      }
    };
    if (map.isStyleLoaded()) {
      syncLayers();
    }
    map.on("load", syncLayers);
    map.on("styledata", syncLayers);
    return () => {
      map.off("load", syncLayers);
      map.off("styledata", syncLayers);
    };
  }, [layers]);

  return (
    <div
      ref={containerRef}
      className="map-canvas"
      role="region"
      aria-label="Hazard map viewport"
      data-testid="map-canvas"
    >
      <div
        data-testid="swipe-handle"
        style={{
          position: "absolute",
          left: "50%",
          top: 0,
          bottom: 0,
          width: 4,
          background: "#22d3ee",
          zIndex: 50,
          cursor: "ew-resize",
          transform: "translateX(-50%)",
        }}
      />
    </div>
  );
};
