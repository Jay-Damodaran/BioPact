# /messaging

**Owner:** Reyan (Person 3: app + social)

Cheers between pact members. **Never stored or logged:** held in memory, delivered once
over Server-Sent Events, and dropped. A cheer for someone offline waits in memory until
they connect (a restart drops it).

- Both people must be active members of the pact (asks `pact_services.membership`).
- Preset cheers or up to 100 characters of your own; 20 per 10 minutes per sender.
- A cheer carries only words, the sender's display name and the pact ID.

| Method | Path | |
|---|---|---|
| GET | `/cheers/presets` | |
| POST | `/cheers` | `{pact_id, to_user_id, preset? , text?}` |
| GET | `/cheers/stream` | EventSource, event `cheer` |
