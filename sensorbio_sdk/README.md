# /sensorbio_sdk

**Owner:** Bilal. One endpoint so the iPhone app can use the SensorBio mobile SDK.

```
POST /sdk/token   logged-in person -> {sdk_token, organization_id, sdk_user_id}
```

The org SDK key (`SENSORBIO_SDK_KEY`, `sbsk_...`, from platform.sensorbio.com → Developer
Tools) stays on the server. Each call asks SensorBio (`POST /sdk/v1/token`, HTTP/2) for a
single-use token worth one SDK sign-in for a few minutes, and never caches one.
`sdk_user_id` is a stable, opaque id for the person (a hash, so it means nothing outside
BioPact). Errors name SensorBio's HTTP status only: never the key, the token or the body.

Without the key the endpoint answers 503 and the rest of BioPact is unaffected.
`main.py` mounts it from `OPTIONAL_ROUTERS` and swaps `current_user` for the real login.
