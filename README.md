# sensor-vote

One transmitter cannot tell a high pressure from its own fault, and an average lets one bad transmitter drag the answer. So the vessel controller itself judges pressure by three transmitters voting. The middle reading is the one used. A transmitter more than 0.5 bar from it for three reports in a row is voted out, and stays out until a person returns it — which is refused while it still disagrees. With two left the higher reading is used, and if those two disagree nothing can be trusted: the feed is closed. The feed is also closed at 8.0 bar, and a closed feed opens only by a reset. The screen subscribes to `plant://vessel/3` and shows the controller's own answers, with what an average would have said beside them and a count of reports with the feed open when it should not be, which stays at 0.

| What happens | The controller |
|---|---|
| Transmitter C drifts +1.2 bar | transmitter C voted out · it read 7.2 bar where the middle reading was 6.0 bar — the feed stays open at 6.0 bar; an average would say 6.4 bar |
| Return C to the vote | refused: transmitter C still reads 7.2 bar against 6.0 bar |
| Transmitter B drifts +1.2 bar | the two transmitters left disagree · no reading can be trusted · feed closed |
| Reset | refused: the two transmitters left still disagree |

## What is here

- `votec/votec.c` — a C stand-in for the controller, the feed valve and the three transmitters. There is no hardware; the drift buttons are stand-ins and are labelled so.
- `vessel_server/` — Dart MCP server (`mcp_server` from pub.dev) that runs the controller, keeps its reports and log as the resource `plant://vessel/3`, and serves the app's page as a `ui://` resource.
- `sensor_vote.mbd/` — the app as a folder of JSON. No build step.
- `captures/` — screenshots taken from AppPlayer by `verify.py`.
- `verify.py`, `verify.sh` — the check.

## Open it in AppPlayer

Build the stand-in once with `cc -O2 -o votec votec.c` in `votec/`. Add a server app with command `dart`, arguments `run <absolute path>/vessel_server/bin/server.dart`. The server finds its own files from where it is, so no working folder is needed.

## Verify

```bash
bash verify.sh
```

Over MCP first, every row of the table, a transmitter exactly 0.5 bar away, a mended transmitter that stays out until it is returned, a transmitter reading low while the pressure reaches 8.0 bar, and one transmitter alone at 8.5 bar, then on the screen.
