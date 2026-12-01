# GIS layer schema for response planning

The response planner reads GeoJSON files uploaded as **GIS layer** evidence. Coordinates must be WGS84 longitude/latitude (EPSG:4326). Each imported file remains an operator-supplied source; the app records its upload timestamp and SHA-256, but does not verify accuracy or freshness.

## Facility points

Use a `Point` geometry. One of these properties must identify the type: `facility_type`, `amenity`, `healthcare`, `category`, `kind`, or `type`. Supported values include `hospital`, `clinic`, `healthcare`, `shelter`, `relief_hub`, `relief centre`, `relief_center`, `fire_station`, and `emergency_service`.

```json
{
  "type": "Feature",
  "id": "facility-001",
  "geometry": { "type": "Point", "coordinates": [80.2707, 13.0827] },
  "properties": { "amenity": "hospital", "name": "Example facility" }
}
```

The coordinates above are only a schema example. Replace them with the facility's verified coordinates and retain source, date, and licensing information with your data.

## Road access segments

Use `LineString` or `MultiLineString` geometry. Set `access_status` or `road_status` to `blocked`, `restricted`, `open`, or `unknown`.

```json
{
  "type": "Feature",
  "id": "road-001",
  "geometry": { "type": "LineString", "coordinates": [[80.26, 13.08], [80.28, 13.09]] },
  "properties": { "access_status": "blocked", "source": "field survey", "observed_at": "2026-12-01T09:00:00+05:30" }
}
```

The planner counts supplied road-status features and uses facility points for nearest-facility distance analysis. It does not yet build a routable graph, evaluate segment topology, or certify any route as safe. A `blocked` property is never treated as independently verified.

## Planning API

After a media asset reaches `COMPLETE` with `inference_performed: true`, call:

```http
POST /api/disaster/assets/{asset_id}/response-plans
Content-Type: application/json
```

```json
{
  "geojson_asset_ids": ["<imported-layer-asset-id>"],
  "available_teams": 4,
  "available_vehicles": 3
}
```

The response includes the six-agent result, source layer IDs/hashes/timestamps, resource assignments, warnings, and a `plan_id`. List plans at `/api/disaster/assets/{asset_id}/response-plans`; retrieve a saved plan at `/api/disaster/assets/{asset_id}/response-plans/{plan_id}`. All recommendations require dispatcher review.
