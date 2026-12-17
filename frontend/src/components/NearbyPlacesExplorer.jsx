import React, { useEffect, useState } from 'react';
import {
  Alert,
  Badge,
  Button,
  ButtonGroup,
  Card,
  Col,
  Form,
  Row,
  Spinner,
} from 'react-bootstrap';
import { MapContainer, Marker, Polyline, Popup, TileLayer, useMap } from 'react-leaflet';
import L from 'leaflet';
import {
  BookmarkCheck,
  BookmarkPlus,
  Calendar,
  Compass,
  ExternalLink,
  List,
  LocateFixed,
  Map as MapIcon,
  Navigation,
  Search,
} from 'lucide-react';
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { useActiveTrip } from '../context/ActiveTripContext';
import { useTheme } from '../context/ThemeContext';
import { extractErrorMessage, placesApi, tripsApi } from '../services/api';
import { formatLocalizedDate, formatNumber } from '../utils/formatters';

const CATEGORIES = [
  { key: 'all', labelKey: 'nearby.categories.all', color: '#0f766e', short: 'All' },
  { key: 'hotels', labelKey: 'nearby.categories.hotels', color: '#0284c7', short: 'H' },
  { key: 'restaurants', labelKey: 'nearby.categories.restaurants', color: '#ea580c', short: 'R' },
  { key: 'transport', labelKey: 'nearby.categories.transport', color: '#7c3aed', short: 'T' },
  { key: 'attractions', labelKey: 'nearby.categories.attractions', color: '#16a34a', short: 'A' },
];

const RADII = [
  { value: 2000, label: '2 km' },
  { value: 5000, label: '5 km' },
  { value: 10000, label: '10 km' },
  { value: 20000, label: '20 km' },
];

function createMarkerIcon(color, label) {
  return L.divIcon({
    className: 'custom-osm-marker',
    html: `<div style="background:${color};color:#fff;width:28px;height:28px;border-radius:50%;display:flex;align-items:center;justify-content:center;font-weight:700;font-size:12px;border:2px solid #fff;box-shadow:0 2px 6px rgba(0,0,0,0.35);">${label}</div>`,
    iconSize: [28, 28],
    iconAnchor: [14, 14],
    popupAnchor: [0, -14],
  });
}

const CATEGORY_ICONS = {
  hotels: createMarkerIcon('#0284c7', 'H'),
  restaurants: createMarkerIcon('#ea580c', 'R'),
  transport: createMarkerIcon('#7c3aed', 'T'),
  attractions: createMarkerIcon('#16a34a', 'A'),
  destination: createMarkerIcon('#0f172a', 'D'),
  user: createMarkerIcon('#dc2626', 'U'),
};

function MapViewportController({ center, zoom }) {
  const map = useMap();
  useEffect(() => {
    if (center && center[0] != null && center[1] != null) {
      map.flyTo(center, zoom || 13, { duration: 0.6 });
    }
  }, [center?.[0], center?.[1], zoom, map]);
  return null;
}

function buildPlaceKey(place) {
  if (place?.externalId) return String(place.externalId);
  return `${(place?.name || place?.placeName || '').trim().toLowerCase()}|${Number(place?.lat || 0).toFixed(4)}|${Number(place?.lon || 0).toFixed(4)}`;
}

export default function NearbyPlacesExplorer({ destination = '' }) {
  const { t } = useTranslation();
  const { palette, language } = useTheme();
  const { trips, activeTrip, activeTripId, loadingTrips, setActiveTripId } = useActiveTrip();

  const searchDestination = (destination || activeTrip?.destination || 'Goa').trim();

  const [category, setCategory] = useState('all');
  const [radius, setRadius] = useState(5000);
  const [viewMode, setViewMode] = useState('split'); // 'split' | 'map' | 'list'

  const [useCurrentLocation, setUseCurrentLocation] = useState(false);
  const [userLocation, setUserLocation] = useState(null);
  const [locationNotice, setLocationNotice] = useState('');

  const [reference, setReference] = useState({ lat: 15.2993, lon: 74.124, name: searchDestination });
  const [mapCenter, setMapCenter] = useState([15.2993, 74.124]);
  const [mapZoom, setMapZoom] = useState(13);

  const [places, setPlaces] = useState([]);
  const [searching, setSearching] = useState(false);
  const [hasSearched, setHasSearched] = useState(false);
  const [error, setError] = useState('');

  // Route & Directions state
  const [selectedPlace, setSelectedPlace] = useState(null);
  const [routeMode, setRouteMode] = useState('driving');
  const [routeData, setRouteData] = useState(null);
  const [routing, setRouting] = useState(false);

  // Saved places state for the active trip (for duplicate prevention + UI indicator)
  const [savedKeys, setSavedKeys] = useState(new Set());
  const [savingPlaceId, setSavingPlaceId] = useState('');
  const [saveFeedback, setSaveFeedback] = useState({ type: '', text: '' });

  // Load saved places whenever active trip changes
  useEffect(() => {
    if (!activeTripId) {
      setSavedKeys(new Set());
      return;
    }
    let active = true;
    tripsApi
      .listSavedPlaces(activeTripId)
      .then((list) => {
        if (!active) return;
        setSavedKeys(new Set((list || []).map((item) => buildPlaceKey(item))));
      })
      .catch(() => {
        if (active) setSavedKeys(new Set());
      });
    return () => {
      active = false;
    };
  }, [activeTripId]);

  const handleRequestLocation = () => {
    setLocationNotice('');
    if (!navigator.geolocation) {
      setLocationNotice(t('nearby.geoNotSupported'));
      setUseCurrentLocation(false);
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const coords = { lat: pos.coords.latitude, lon: pos.coords.longitude };
        setUserLocation(coords);
        setUseCurrentLocation(true);
        setMapCenter([coords.lat, coords.lon]);
        setLocationNotice(t('nearby.usingCurrentNotice'));
        handleSearch(category, radius, true, coords);
      },
      () => {
        setUseCurrentLocation(false);
        setLocationNotice(t('nearby.geoDeniedNotice'));
      },
      { enableHighAccuracy: false, timeout: 8000 }
    );
  };

  const handleSearch = async (
    overrideCat = category,
    overrideRadius = radius,
    overrideUseCurrent = useCurrentLocation,
    overrideUserLoc = userLocation,
    overrideDestination = searchDestination
  ) => {
    setError('');
    setSaveFeedback({ type: '', text: '' });
    setSearching(true);
    setHasSearched(true);
    setRouteData(null);

    try {
      const params = {
        category: overrideCat,
        radius: overrideRadius,
      };
      if (overrideUseCurrent && overrideUserLoc) {
        params.lat = overrideUserLoc.lat;
        params.lon = overrideUserLoc.lon;
      } else {
        params.destination = overrideDestination;
      }

      const res = await placesApi.nearby(params);
      setReference(res.reference);
      setMapCenter([res.reference.lat, res.reference.lon]);
      setMapZoom(overrideRadius >= 15000 ? 11 : overrideRadius >= 10000 ? 12 : 13);
      setPlaces(res.places || []);
    } catch (err) {
      setError(extractErrorMessage(err));
      setPlaces([]);
    } finally {
      setSearching(false);
    }
  };

  // Search automatically when active trip / destination changes
  useEffect(() => {
    if (useCurrentLocation && userLocation) return;
    if (searchDestination.length < 2) return;
    const timer = setTimeout(() => {
      handleSearch(category, radius, false, null, searchDestination);
    }, 600);
    return () => clearTimeout(timer);
  }, [searchDestination, activeTripId]);

  const handleGetDirections = async (place, modeOverride = routeMode) => {
    setSelectedPlace(place);
    setError('');
    setRouting(true);

    const originLat = useCurrentLocation && userLocation ? userLocation.lat : reference.lat;
    const originLon = useCurrentLocation && userLocation ? userLocation.lon : reference.lon;

    try {
      const route = await placesApi.route({
        originLat,
        originLon,
        destLat: place.lat,
        destLon: place.lon,
        mode: modeOverride,
      });
      setRouteData(route);
      setMapCenter([place.lat, place.lon]);
      setMapZoom(14);
    } catch (err) {
      setRouteData(null);
      setError(extractErrorMessage(err));
    } finally {
      setRouting(false);
    }
  };

  const buildGoogleMapsPlaceUrl = (place) => {
    const query = place.name
      ? `${place.name}, ${place.address && !place.address.includes('not listed') ? place.address : searchDestination}`
      : `${place.lat},${place.lon}`;
    return `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(query)}`;
  };

  const buildGoogleMapsDirectionsUrl = (place) => {
    const originLat = useCurrentLocation && userLocation ? userLocation.lat : reference.lat;
    const originLon = useCurrentLocation && userLocation ? userLocation.lon : reference.lon;
    const mode = routeMode === 'walking' ? 'walking' : 'driving';
    return `https://www.google.com/maps/dir/?api=1&origin=${originLat},${originLon}&destination=${place.lat},${place.lon}&travelmode=${mode}`;
  };

  const handleSaveToCurrentTrip = async (place) => {
    if (!activeTrip?.id) {
      setSaveFeedback({
        type: 'warning',
        text: t('nearby.noActiveTripPrompt'),
      });
      return;
    }

    const placeKey = buildPlaceKey(place);
    if (savedKeys.has(placeKey)) {
      setSaveFeedback({
        type: 'info',
        text: t('nearby.alreadySavedNotice', { name: place.name, trip: activeTrip.tripName }),
      });
      return;
    }

    setSavingPlaceId(placeKey);
    setSaveFeedback({ type: '', text: '' });
    try {
      await tripsApi.savePlace(activeTrip.id, {
        externalId: place.externalId,
        placeName: place.name,
        category: place.category,
        address: place.address,
        lat: place.lat,
        lon: place.lon,
        estimatedPrice: place.estimatedPrice ?? null,
        mapUrl: buildGoogleMapsPlaceUrl(place),
      });
      setSavedKeys((prev) => new Set([...prev, placeKey]));
      setSaveFeedback({
        type: 'success',
        text: t('nearby.savedToCurrentSuccess', {
          name: place.name,
          trip: activeTrip.tripName,
        }),
      });
    } catch (err) {
      setSaveFeedback({
        type: 'warning',
        text: extractErrorMessage(err),
      });
    } finally {
      setSavingPlaceId('');
    }
  };

  const targetLabel = useCurrentLocation ? t('nearby.yourLocationWord') : searchDestination;

  return (
    <Card className="card-modern p-4 mb-4">
      <div className="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
        <div>
          <h5 className="fw-bold mb-0 d-flex align-items-center gap-2">
            <Compass size={20} className="text-primary" />
            {t('nearby.title')}
          </h5>
          <small className="text-muted">{t('nearby.subtitle')}</small>
        </div>

        <ButtonGroup size="sm">
          <Button
            variant={viewMode === 'split' ? 'primary' : 'outline-secondary'}
            onClick={() => setViewMode('split')}
          >
            {t('nearby.viewModes.split')}
          </Button>
          <Button
            variant={viewMode === 'map' ? 'primary' : 'outline-secondary'}
            onClick={() => setViewMode('map')}
            className="d-flex align-items-center gap-1"
          >
            <MapIcon size={14} /> {t('nearby.viewModes.map')}
          </Button>
          <Button
            variant={viewMode === 'list' ? 'primary' : 'outline-secondary'}
            onClick={() => setViewMode('list')}
            className="d-flex align-items-center gap-1"
          >
            <List size={14} /> {t('nearby.viewModes.list')}
          </Button>
        </ButtonGroup>
      </div>

      {/* Current / Active Trip Summary Banner */}
      {loadingTrips ? (
        <div className="small text-muted mb-3 d-flex align-items-center gap-2">
          <Spinner size="sm" animation="border" /> {t('app.loading')}
        </div>
      ) : activeTrip ? (
        <Alert
          variant="light"
          className="border py-2 px-3 mb-3 d-flex flex-wrap justify-content-between align-items-center gap-2"
        >
          <div>
            <div className="d-flex flex-wrap align-items-center gap-2">
              <Badge bg="primary">{t('nearby.currentTripLabel')}</Badge>
              <Link to={`/trips/${activeTrip.id}`} className="fw-bold text-decoration-none">
                {activeTrip.tripName}
              </Link>
              <Badge bg={activeTrip.tripType === 'one_way' || (!activeTrip.tripType && !activeTrip.endDate) ? 'secondary' : 'info'}>
                {activeTrip.tripType === 'one_way' || (!activeTrip.tripType && !activeTrip.endDate)
                  ? t('tripDetails.oneWayLabel')
                  : t('tripDetails.roundTripLabel')}
              </Badge>
              <Badge bg="secondary">
                {t(`tripStatus.${activeTrip.status}`, { defaultValue: activeTrip.status })}
              </Badge>
            </div>
            <div className="small text-muted mt-1 d-flex flex-wrap align-items-center gap-2">
              <span>
                {activeTrip.tripType === 'one_way' || (!activeTrip.tripType && !activeTrip.endDate)
                  ? `${activeTrip.origin} → ${activeTrip.destination}`
                  : `${activeTrip.origin} → ${activeTrip.destination} → ${activeTrip.origin}`}
              </span>
              <span className="d-inline-flex align-items-center gap-1">
                <Calendar size={12} />
                {formatLocalizedDate(activeTrip.startDate, language)}
                {activeTrip.tripType !== 'one_way' && activeTrip.endDate && (
                  <>
                    {' – '}
                    {formatLocalizedDate(activeTrip.endDate, language)}
                  </>
                )}
              </span>
            </div>
          </div>

          {trips.length > 1 && (
            <div className="d-flex align-items-center gap-2">
              <span className="small text-muted text-nowrap">{t('nearby.changeTripLabel')}</span>
              <Form.Select
                size="sm"
                value={activeTripId}
                onChange={(e) => {
                  setUseCurrentLocation(false);
                  setLocationNotice('');
                  setActiveTripId(e.target.value);
                }}
                style={{ minWidth: '180px' }}
                aria-label={t('nearby.changeTripLabel')}
              >
                {trips.map((tr) => (
                  <option key={tr.id} value={tr.id}>
                    {tr.tripName} ({tr.destination})
                  </option>
                ))}
              </Form.Select>
            </div>
          )}
        </Alert>
      ) : (
        <Alert
          variant="warning"
          className="py-2 px-3 small mb-3 d-flex flex-wrap justify-content-between align-items-center gap-2"
        >
          <span>{t('nearby.noActiveTripPrompt')}</span>
          <div className="d-flex gap-2">
            <Button as={Link} to="/trips" size="sm" variant="outline-primary">
              {t('nav.myTrips')}
            </Button>
            <Button as={Link} to="/trips/new" size="sm" className="btn-teal">
              {t('nav.createTrip')}
            </Button>
          </div>
        </Alert>
      )}

      {/* Category & Radius Controls */}
      <Row className="g-2 align-items-center mb-3">
        <Col lg={6}>
          <div className="d-flex flex-wrap gap-1">
            {CATEGORIES.map((c) => (
              <Button
                key={c.key}
                size="sm"
                disabled={searching}
                variant={category === c.key ? 'primary' : 'outline-secondary'}
                onClick={() => {
                  setCategory(c.key);
                  handleSearch(c.key, radius);
                }}
              >
                {t(c.labelKey)}
              </Button>
            ))}
          </div>
        </Col>

        <Col sm={4} lg={2}>
          <Form.Select
            size="sm"
            disabled={searching}
            value={radius}
            onChange={(e) => {
              const nextR = Number(e.target.value);
              setRadius(nextR);
              handleSearch(category, nextR);
            }}
          >
            {RADII.map((r) => (
              <option key={r.value} value={r.value}>
                {t('nearby.radiusOption', { label: r.label })}
              </option>
            ))}
          </Form.Select>
        </Col>

        <Col sm={8} lg={4} className="d-flex gap-2 justify-content-lg-end">
          <Button
            size="sm"
            variant={useCurrentLocation ? 'danger' : 'outline-secondary'}
            onClick={
              useCurrentLocation
                ? () => {
                    setUseCurrentLocation(false);
                    setLocationNotice(
                      t('nearby.switchedBackNotice', { destination: searchDestination })
                    );
                    handleSearch(category, radius, false, null, searchDestination);
                  }
                : handleRequestLocation
            }
            className="d-flex align-items-center gap-1"
          >
            <LocateFixed size={14} />
            {useCurrentLocation ? t('nearby.usingMyLocation') : t('nearby.useMyLocation')}
          </Button>

          <Button
            size="sm"
            className="btn-teal d-flex align-items-center gap-1"
            onClick={() => handleSearch()}
            disabled={searching}
          >
            {searching ? <Spinner size="sm" animation="border" /> : <Search size={14} />}
            {t('common.search')}
          </Button>
        </Col>
      </Row>

      <div className="d-flex flex-wrap align-items-center gap-2 small text-muted mb-3">
        <span>{t('nearby.routeModeLabel')}</span>
        <ButtonGroup size="sm">
          <Button
            variant={routeMode === 'driving' ? 'dark' : 'outline-secondary'}
            onClick={() => {
              setRouteMode('driving');
              if (selectedPlace) handleGetDirections(selectedPlace, 'driving');
            }}
          >
            {t('nearby.driving')}
          </Button>
          <Button
            variant={routeMode === 'walking' ? 'dark' : 'outline-secondary'}
            onClick={() => {
              setRouteMode('walking');
              if (selectedPlace) handleGetDirections(selectedPlace, 'walking');
            }}
          >
            {t('nearby.walking')}
          </Button>
        </ButtonGroup>
      </div>

      {locationNotice && <Alert variant="info" className="py-2 px-3 small mb-3">{locationNotice}</Alert>}
      {error && <Alert variant="danger" className="py-2 px-3 small mb-3">{error}</Alert>}
      {saveFeedback.text && (
        <Alert
          variant={saveFeedback.type}
          dismissible
          onClose={() => setSaveFeedback({ type: '', text: '' })}
          className="py-2 px-3 small mb-3"
        >
          {saveFeedback.text}
        </Alert>
      )}

      {routeData && selectedPlace && (
        <Alert variant="primary" className="py-2 px-3 small mb-3 d-flex flex-wrap justify-content-between align-items-center gap-2">
          <div>
            <strong>
              {t('nearby.routeSummary', {
                place: selectedPlace.name,
                mode: t(`nearby.${routeData.mode}`, { defaultValue: routeData.mode }),
                distance: formatNumber(routeData.distanceKm, language),
                minutes: formatNumber(routeData.durationMinutes, language),
              })}
            </strong>{' '}
            <span className="text-muted">({routeData.note})</span>
          </div>
          <Button
            as="a"
            href={buildGoogleMapsDirectionsUrl(selectedPlace)}
            target="_blank"
            rel="noopener noreferrer"
            size="sm"
            variant="outline-primary"
            className="d-flex align-items-center gap-1"
          >
            <ExternalLink size={13} /> {t('nearby.openGoogleMaps')}
          </Button>
        </Alert>
      )}

      <Row className="g-3">
        {viewMode !== 'list' && (
          <Col lg={viewMode === 'split' ? 6 : 12}>
            <div style={{ height: '420px', width: '100%', borderRadius: '10px', overflow: 'hidden', border: '1px solid var(--tb-border)' }}>
              <MapContainer center={mapCenter} zoom={mapZoom} style={{ height: '100%', width: '100%' }}>
                <MapViewportController center={mapCenter} zoom={mapZoom} />
                <TileLayer
                  attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
                  url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
                />

                <Marker position={[reference.lat, reference.lon]} icon={CATEGORY_ICONS.destination}>
                  <Popup>
                    <strong>{t('nearby.searchRefTitle')}</strong>
                    <div>{reference.name}</div>
                  </Popup>
                </Marker>

                {userLocation && (
                  <Marker position={[userLocation.lat, userLocation.lon]} icon={CATEGORY_ICONS.user}>
                    <Popup>
                      <strong>{t('nearby.userLocTitle')}</strong>
                    </Popup>
                  </Marker>
                )}

                {places.map((p) => {
                  const placeKey = buildPlaceKey(p);
                  const alreadySaved = savedKeys.has(placeKey);
                  return (
                    <Marker
                      key={p.externalId}
                      position={[p.lat, p.lon]}
                      icon={CATEGORY_ICONS[p.category] || CATEGORY_ICONS.attractions}
                    >
                      <Popup>
                        <div style={{ minWidth: '190px' }}>
                          <strong>{p.name}</strong>
                          <div className="small text-muted mb-1">
                            {p.subType} • {t('nearby.awayLabel', { km: formatNumber(p.distanceKm, language) })}
                          </div>
                          <div className="small mb-2">{p.address}</div>
                          <div className="d-flex flex-wrap gap-1">
                            <Button
                              size="sm"
                              variant="primary"
                              onClick={() => handleGetDirections(p)}
                            >
                              {t('nearby.directionsBtn')}
                            </Button>
                            <Button
                              size="sm"
                              variant={alreadySaved ? 'success' : 'outline-success'}
                              disabled={!activeTrip || alreadySaved || savingPlaceId === placeKey}
                              onClick={() => handleSaveToCurrentTrip(p)}
                            >
                              {alreadySaved ? t('nearby.savedBadge') : t('nearby.saveToCurrentTripBtn')}
                            </Button>
                          </div>
                        </div>
                      </Popup>
                    </Marker>
                  );
                })}

                {routeData?.geometry?.length > 0 && (
                  <Polyline positions={routeData.geometry} color={palette.primary} weight={4} />
                )}
              </MapContainer>
            </div>
          </Col>
        )}

        {viewMode !== 'map' && (
          <Col lg={viewMode === 'split' ? 6 : 12}>
            <div style={{ maxHeight: '420px', overflowY: 'auto' }}>
              {searching ? (
                <div className="text-center py-5 text-muted">
                  <Spinner animation="border" size="sm" className="me-2" />
                  {t('nearby.searchingOSM', { destination: searchDestination })}
                </div>
              ) : places.length === 0 ? (
                <Alert variant="light" className="border small text-center py-4">
                  {hasSearched
                    ? t('nearby.noMappedPlaces', { km: radius / 1000, target: targetLabel })
                    : t('nearby.clickSearchPrompt', { target: targetLabel })}
                </Alert>
              ) : (
                places.map((p) => {
                  const placeKey = buildPlaceKey(p);
                  const alreadySaved = savedKeys.has(placeKey);
                  return (
                    <Card key={p.externalId} className="border mb-2 p-3">
                      <div className="d-flex justify-content-between align-items-start gap-2">
                        <div>
                          <div className="fw-semibold">{p.name}</div>
                          <div className="small text-muted mb-1">
                            <Badge bg="secondary" className="me-1">
                              {t(`nearby.categories.${p.category}`, { defaultValue: p.category })}
                            </Badge>
                            <Badge bg="light" text="dark" className="border me-1">
                              {p.subType}
                            </Badge>
                            <span>{t('nearby.awayLabel', { km: formatNumber(p.distanceKm, language) })}</span>
                            {p.stars && <span> • {p.stars}★ (OSM)</span>}
                            {p.cuisine && <span> • {p.cuisine}</span>}
                          </div>
                          <div className="small text-muted">{p.address}</div>
                          <div className="small text-secondary">
                            {t('nearby.coordsLabel')} {p.lat.toFixed(4)}, {p.lon.toFixed(4)}
                          </div>
                        </div>
                      </div>

                      <div className="d-flex flex-wrap gap-2 mt-2">
                        <Button
                          size="sm"
                          variant="outline-secondary"
                          onClick={() => {
                            setMapCenter([p.lat, p.lon]);
                            setMapZoom(15);
                            if (viewMode === 'list') setViewMode('split');
                          }}
                        >
                          {t('nearby.viewOnMapBtn')}
                        </Button>
                        <Button
                          size="sm"
                          variant="outline-primary"
                          onClick={() => handleGetDirections(p)}
                          disabled={routing}
                          className="d-flex align-items-center gap-1"
                        >
                          <Navigation size={13} /> {t('nearby.getDirectionsBtn')}
                        </Button>
                        <Button
                          as="a"
                          href={buildGoogleMapsDirectionsUrl(p)}
                          target="_blank"
                          rel="noopener noreferrer"
                          size="sm"
                          variant="outline-dark"
                          className="d-flex align-items-center gap-1"
                        >
                          <ExternalLink size={13} /> {t('nearby.googleMapsBtn')}
                        </Button>
                        <Button
                          size="sm"
                          variant={alreadySaved ? 'success' : undefined}
                          className={`${alreadySaved ? '' : 'btn-teal'} d-flex align-items-center gap-1`}
                          onClick={() => handleSaveToCurrentTrip(p)}
                          disabled={!activeTrip || alreadySaved || savingPlaceId === placeKey}
                        >
                          {alreadySaved ? <BookmarkCheck size={13} /> : <BookmarkPlus size={13} />}
                          {savingPlaceId === placeKey
                            ? t('common.saving')
                            : alreadySaved
                              ? t('nearby.savedBadge')
                              : t('nearby.saveToCurrentTripBtn')}
                        </Button>
                      </div>
                    </Card>
                  );
                })
              )}
            </div>
          </Col>
        )}
      </Row>
    </Card>
  );
}
