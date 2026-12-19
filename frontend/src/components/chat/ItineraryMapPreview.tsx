import { useEffect, useMemo, useRef, useState } from "react";
import type { GeoJSONSource, Map as MapLibreMap, Marker } from "maplibre-gl";

import type { ItineraryStopPreview } from "@/data-provider/Conversations";

import styles from "./ItineraryPreviewCard.module.css";

type MapLibreModule = typeof import("maplibre-gl");

interface ItineraryMapPreviewProps {
  stops: ItineraryStopPreview[];
  activeStopId: string | null;
  onSelectStop: (stopId: string) => void;
}

interface MappableStop {
  stop: ItineraryStopPreview;
  latitude: number;
  longitude: number;
}

const AMAP_RASTER_STYLE = {
  version: 8 as const,
  sources: {
    "amap-base": {
      type: "raster" as const,
      tiles: [
        "https://webrd01.is.autonavi.com/appmaptile?lang=zh_cn&size=1&scale=1&style=7&x={x}&y={y}&z={z}",
        "https://webrd02.is.autonavi.com/appmaptile?lang=zh_cn&size=1&scale=1&style=7&x={x}&y={y}&z={z}",
        "https://webrd03.is.autonavi.com/appmaptile?lang=zh_cn&size=1&scale=1&style=7&x={x}&y={y}&z={z}",
        "https://webrd04.is.autonavi.com/appmaptile?lang=zh_cn&size=1&scale=1&style=7&x={x}&y={y}&z={z}",
      ],
      tileSize: 256,
      attribution: "© 高德地图",
    },
  },
  layers: [
    {
      id: "amap-base",
      type: "raster" as const,
      source: "amap-base",
    },
  ],
};

const MapFallback = ({ title, description }: { title: string; description: string }) => (
  <div className={styles.mapFallback} role="status">
    <strong>{title}</strong>
    <span>{description}</span>
  </div>
);

const MapCanvas = ({
  stops,
  activeStopId,
  onSelectStop,
}: {
  stops: MappableStop[];
  activeStopId: string | null;
  onSelectStop: (stopId: string) => void;
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<MapLibreMap | null>(null);
  const libraryRef = useRef<MapLibreModule | null>(null);
  const markersRef = useRef<Marker[]>([]);
  const onSelectRef = useRef(onSelectStop);
  const [ready, setReady] = useState(false);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    onSelectRef.current = onSelectStop;
  }, [onSelectStop]);

  useEffect(() => {
    let disposed = false;
    let loaded = false;
    const timeout = window.setTimeout(() => {
      if (!disposed && !loaded) {
        setFailed(true);
      }
    }, 7000);

    void import("maplibre-gl/dist/maplibre-gl.css");
    void import("maplibre-gl")
      .then((module) => {
        if (disposed || !containerRef.current) {
          return;
        }
        libraryRef.current = module;
        const map = new module.Map({
          container: containerRef.current,
          style: AMAP_RASTER_STYLE,
          center: [0, 20],
          zoom: 1,
          attributionControl: false,
        });
        map.addControl(new module.NavigationControl({ showCompass: false }), "top-right");
        map.addControl(new module.AttributionControl({ compact: true }), "bottom-right");
        mapRef.current = map;
        map.on("error", () => {
          if (!disposed && !loaded) {
            setFailed(true);
          }
        });
        map.on("load", () => {
          loaded = true;
          if (!disposed) {
            window.clearTimeout(timeout);
            setReady(true);
          }
        });
      })
      .catch(() => {
        if (!disposed) {
          window.clearTimeout(timeout);
          setFailed(true);
        }
      });

    return () => {
      disposed = true;
      window.clearTimeout(timeout);
      markersRef.current.forEach((marker) => marker.remove());
      markersRef.current = [];
      mapRef.current?.remove();
      mapRef.current = null;
      libraryRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    const library = libraryRef.current;
    if (!ready || !map || !library) {
      return;
    }

    markersRef.current.forEach((marker) => marker.remove());
    markersRef.current = stops.map(({ stop, latitude, longitude }) => {
      const element = document.createElement("button");
      element.type = "button";
      element.className = styles.mapMarker;
      element.dataset.stopId = stop.id;
      element.dataset.active = String(stop.id === activeStopId);
      element.textContent = String(stop.order);
      element.setAttribute("aria-label", `第 ${stop.order} 站：${stop.title}`);
      element.addEventListener("click", () => onSelectRef.current(stop.id));
      return new library.Marker({ element }).setLngLat([longitude, latitude]).addTo(map);
    });
  }, [activeStopId, ready, stops]);

  useEffect(() => {
    const map = mapRef.current;
    const library = libraryRef.current;
    if (!ready || !map || !library) {
      return;
    }

    const routeData = {
      type: "Feature",
      properties: {},
      geometry: {
        type: "LineString",
        coordinates: stops.map(({ longitude, latitude }) => [longitude, latitude]),
      },
    } as const;
    const source = map.getSource("preview-route") as GeoJSONSource | undefined;
    if (source) {
      source.setData(routeData);
    } else {
      map.addSource("preview-route", { type: "geojson", data: routeData });
      map.addLayer({
        id: "preview-route-line",
        type: "line",
        source: "preview-route",
        paint: {
          "line-color": "#496274",
          "line-width": 2,
          "line-dasharray": [2, 2],
          "line-opacity": 0.72,
        },
      });
    }

    const first = stops[0];
    const bounds = stops.reduce(
      (current, { longitude, latitude }) => current.extend([longitude, latitude]),
      new library.LngLatBounds(
        [first.longitude, first.latitude],
        [first.longitude, first.latitude],
      ),
    );
    map.fitBounds(bounds, { padding: 42, maxZoom: 13.5, duration: 0 });
  }, [ready, stops]);

  useEffect(() => {
    const map = mapRef.current;
    if (!ready || !map) {
      return;
    }
    const active = stops.find(({ stop }) => stop.id === activeStopId);
    if (active) {
      map.easeTo({
        center: [active.longitude, active.latitude],
        zoom: Math.max(map.getZoom(), 13),
        duration: 320,
      });
    }
  }, [activeStopId, ready, stops]);

  if (failed) {
    return <MapFallback title="地图暂时无法加载" description="行程时间线仍可正常查看。" />;
  }

  return (
    <div className={styles.mapFrame}>
      <div ref={containerRef} className={styles.map} />
      {!ready && (
        <div className={styles.mapLoading} role="status">
          正在加载地图…
        </div>
      )}
    </div>
  );
};

export const ItineraryMapPreview = ({
  stops,
  activeStopId,
  onSelectStop,
}: ItineraryMapPreviewProps) => {
  const mappableStops = useMemo<MappableStop[]>(
    () =>
      stops.flatMap((stop) =>
        stop.coordinate
          ? [
              {
                stop,
                latitude: stop.coordinate.latitude,
                longitude: stop.coordinate.longitude,
              },
            ]
          : [],
      ),
    [stops],
  );

  if (mappableStops.length === 0) {
    return <MapFallback title="地图位置待解析" description="当前行程仍保留完整地点顺序。" />;
  }

  return (
    <MapCanvas stops={mappableStops} activeStopId={activeStopId} onSelectStop={onSelectStop} />
  );
};
