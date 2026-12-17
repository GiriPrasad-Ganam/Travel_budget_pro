import React from 'react';
import { MapContainer, Marker, Popup, TileLayer } from 'react-leaflet';
import L from 'leaflet';

// Fix default marker icon in Vite/Leaflet bundles
delete L.Icon.Default.prototype._getIconUrl;
L.Icon.Default.mergeOptions({
  iconRetinaUrl: 'https://unpkg.com/leaflet@1.9.4/dist/images/marker-icon-2x.png',
  iconUrl: 'https://unpkg.com/leaflet@1.9.4/dist/images/marker-icon.png',
  shadowUrl: 'https://unpkg.com/leaflet@1.9.4/dist/images/marker-shadow.png',
});

const DESTINATION_COORDS = {
  goa: [15.2993, 74.124],
  mumbai: [19.076, 72.8777],
  delhi: [28.6139, 77.209],
  bengaluru: [12.9716, 77.5946],
  jaipur: [26.9124, 75.7873],
  manali: [32.2432, 77.1892],
  kerala: [10.8505, 76.2711],
  paris: [48.8566, 2.3522],
  london: [51.5072, -0.1276],
  tokyo: [35.6762, 139.6503],
};

export default function MapPreview({ destination = 'Goa', height = '240px' }) {
  const key = destination.trim().toLowerCase();
  const center =
    Object.entries(DESTINATION_COORDS).find(([k]) => key.includes(k))?.[1] || [
      20.5937, 78.9629,
    ];

  return (
    <div style={{ height, width: '100%', borderRadius: '10px', overflow: 'hidden' }}>
      <MapContainer center={center} zoom={10} style={{ height: '100%', width: '100%' }}>
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        <Marker position={center}>
          <Popup>{destination}</Popup>
        </Marker>
      </MapContainer>
    </div>
  );
}
