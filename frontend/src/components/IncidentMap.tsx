import { useEffect, useMemo, useRef } from "react";
import L from "leaflet";
import {
  MapContainer,
  Marker,
  Popup,
  TileLayer,
  Tooltip,
  useMap,
} from "react-leaflet";
import { ArrowUpRight, MapPin } from "lucide-react";
import type { MapPoint } from "../types";
import { timeAgo, truncate } from "../utils";
import { PriorityBadge, StatusBadge } from "./Badges";

interface IncidentMapProps {
  points: MapPoint[];
  center: { lat: number; lon: number };
  selectedRef?: string | null;
  onSelect?: (ref: string) => void;
  interactive?: boolean;
  fitPoints?: boolean;
  className?: string;
}

export function IncidentMap({
  points,
  center,
  selectedRef = null,
  onSelect,
  interactive = true,
  fitPoints = false,
  className = "",
}: IncidentMapProps) {
  const focusPoint = useMemo(
    () => points.find((point) => point.ref === selectedRef) ?? null,
    [points, selectedRef],
  );

  return (
    <div className={`map-canvas ${className}`.trim()}>
      <MapContainer
        center={[center.lat, center.lon]}
        zoom={14}
        minZoom={11}
        maxZoom={19}
        scrollWheelZoom={interactive}
        dragging={interactive}
        zoomControl={interactive}
        className="leaflet-map"
      >
        <TileLayer
          url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          maxZoom={19}
        />
        <MapResizer />
        {fitPoints ? <FitMapToPoints points={points} /> : null}
        <MapFocus point={focusPoint} />
        {points.map((point) => {
          const selected = point.ref === selectedRef;
          return (
            <Marker
              key={point.ref}
              position={[point.lat, point.lon]}
              icon={markerIcon(point, selected)}
              zIndexOffset={selected ? 1000 : 0}
              eventHandlers={{
                click: () => {
                  if (onSelect) onSelect(point.ref);
                },
              }}
            >
              <Tooltip direction="top" offset={[0, -10]} opacity={1} className="incident-tooltip">
                <span className="tooltip-ref">{point.ref}</span>
                <span>{truncate(point.title, 54)}</span>
              </Tooltip>
              <Popup className="incident-popup" closeButton={false} offset={[0, -6]}>
                <div className="map-popup-card">
                  <div className="map-popup-top">
                    <PriorityBadge band={point.band} score={point.score} />
                    <StatusBadge status={point.status} />
                  </div>
                  <strong>{point.title}</strong>
                  <div className="map-popup-meta">
                    <span>
                      <MapPin size={12} aria-hidden="true" />
                      {point.location_label}
                    </span>
                    <span>{truncate(point.category_label, 30)}</span>
                  </div>
                  <div className="map-popup-foot">
                    <span>{timeAgo(point.created_at)}</span>
                    {onSelect ? (
                      <button type="button" onClick={() => onSelect(point.ref)}>
                        Open incident
                        <ArrowUpRight size={13} aria-hidden="true" />
                      </button>
                    ) : null}
                  </div>
                </div>
              </Popup>
            </Marker>
          );
        })}
      </MapContainer>

      <div className="map-inset-note">
        <span className="live-dot" />
        {points.length} active {points.length === 1 ? "incident" : "incidents"} plotted
      </div>

      {!points.length ? (
        <div className="map-empty">
          <span className="map-empty-icon">
            <MapPin size={20} aria-hidden="true" />
          </span>
          <strong>No mapped incidents</strong>
          <p>Active incidents with a resolved location will appear here.</p>
        </div>
      ) : null}
    </div>
  );
}

function markerIcon(point: MapPoint, selected: boolean) {
  const approximate = point.location_precision === "approximate" ? " is-approximate" : "";
  const selectedClass = selected ? " is-selected" : "";
  const pulse = point.band === "P1" ? '<span class="marker-pulse"></span>' : "";
  return L.divIcon({
    className: "incident-marker-host",
    html: `<span class="map-marker marker-${point.band.toLowerCase()}${selectedClass}${approximate}">${pulse}<span class="marker-halo"></span><span class="marker-core"></span></span>`,
    iconSize: [30, 30],
    iconAnchor: [15, 15],
    popupAnchor: [0, -8],
  });
}

function MapFocus({ point }: { point: MapPoint | null }) {
  const map = useMap();
  const lastRef = useRef<string | null>(null);

  useEffect(() => {
    if (!point || lastRef.current === point.ref) return;
    lastRef.current = point.ref;
    map.flyTo([point.lat, point.lon], Math.max(map.getZoom(), 16), { duration: 0.7 });
  }, [map, point]);

  return null;
}

function FitMapToPoints({ points }: { points: MapPoint[] }) {
  const map = useMap();
  const fitted = useRef(false);

  useEffect(() => {
    if (fitted.current || !points.length) return;
    fitted.current = true;
    const bounds = L.latLngBounds(points.map((point) => [point.lat, point.lon] as [number, number]));
    map.fitBounds(bounds, { padding: [46, 46], maxZoom: 15 });
  }, [map, points]);

  return null;
}

function MapResizer() {
  const map = useMap();

  useEffect(() => {
    const resize = () => map.invalidateSize();
    const timer = window.setTimeout(resize, 120);
    window.addEventListener("resize", resize);
    return () => {
      window.clearTimeout(timer);
      window.removeEventListener("resize", resize);
    };
  }, [map]);

  return null;
}
