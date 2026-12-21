import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:mcp_server/mcp_server.dart';

import 'serve_bundle.dart';

/// vessel_server — reactor vessel 3 of a resin plant.
///
/// One transmitter cannot tell a high pressure from its own fault, and an
/// average lets one bad transmitter drag the answer. So the vessel
/// controller itself judges pressure by three transmitters voting: the
/// middle reading is used, one that stays away from it is voted out and
/// stays out until a person returns it, and when the two left disagree the
/// feed is closed. The screen shows the controller's own answers, with what
/// an average would have said beside them. The controller is
/// `../votec/votec`, a C stand-in — there is no hardware.
void main(List<String> args) async {
  // Relative paths below are the server folder's, wherever the server is started from.
  Directory.current = File.fromUri(Platform.script).parent.parent;
  const config = McpServerConfig(
    name: 'Sensor Vote',
    version: '1.0.0',
    capabilities: ServerCapabilities(
      tools: ToolsCapability(listChanged: true),
      resources: ResourcesCapability(listChanged: true, subscribe: true),
    ),
  );
  final server = McpServer.createServer(config);
  final vessel = VesselServer(server)..register();
  registerBundleUi(server, '../sensor_vote.mbd');
  final transport = McpServer.createStdioTransport().get();
  server.connect(transport);
  await vessel.start('../votec/votec');
  // A stdio server lives as long as its client: when the client closes
  // the connection, the process ends with it.
  await transport.onClose;
  exit(0);
}

class VesselServer {
  VesselServer(this.server);

  final Server server;

  static const _uri = 'plant://vessel/3';
  static const _high = 80;

  late Process _proc;
  var _seen = false;
  var _readings = const [0, 0, 0];
  var _out = const [0, 0, 0];
  var _used = 0;
  var _split = false;
  var _feed = true;

  /// Reports seen with the feed open at high pressure or with the two transmitters left disagreeing.
  /// The controller never makes one.
  var _openUnsafe = 0;
  final _log = <String>[];

  Future<void> start(String path) async {
    _proc = await Process.start(path, const []);
    _proc.stdout.transform(utf8.decoder).transform(const LineSplitter()).listen((line) {
      final m = jsonDecode(line) as Map;
      if (m.containsKey('event')) {
        _log.add('controller: ${m['event']}');
      } else {
        _seen = true;
        _readings = [for (final v in m['r'] as List) (v as num).toInt()];
        _out = [for (final v in m['out'] as List) (v as num).toInt()];
        _used = (m['used'] as num).toInt();
        _split = m['split'] == 1;
        _feed = m['feed'] == 1;
        if (_feed && (_split || _used >= _high)) _openUnsafe++;
      }
      server.notifyResourceUpdated(_uri);
    });
  }

  String _bar(int tenths) => '${tenths ~/ 10}.${tenths % 10} bar';

  Map<String, Object> state() {
    final mean = (_readings[0] + _readings[1] + _readings[2] + 1) ~/ 3;
    return {
      'used': !_seen
          ? 'waiting for the controller'
          : _split
              ? 'no trusted reading · feed ${_feed ? 'open' : 'CLOSED'}'
              : '${_bar(_used)} · feed ${_feed ? 'open' : 'CLOSED'}',
      'alert': _seen && !_feed,
      'transmitters': !_seen
          ? ''
          : [
              for (var i = 0; i < 3; i++) '${'ABC'[i]} ${_bar(_readings[i])}${_out[i] == 1 ? ' (voted out)' : ''}'
            ].join(' · '),
      'average': !_seen ? '' : 'an average of the three would say ${_bar(mean)}',
      'never': 'reports with the feed open at 8.0 bar or with the two left disagreeing: $_openUnsafe',
      'log': [for (final l in _log.length > 7 ? _log.sublist(_log.length - 7) : _log) {'line': l}],
      'source': 'C stand-in controller, feed valve and transmitters, no hardware',
    };
  }

  void register() {
    server.addResource(
      uri: _uri,
      name: 'Vessel 3',
      description: 'The three transmitters, the pressure used, the feed and the controller log',
      mimeType: 'application/json',
      handler: (uri, params) async => ReadResourceResult(contents: [
        ResourceContentInfo(uri: _uri, mimeType: 'application/json', text: jsonEncode(state())),
      ]),
    );
    CallToolResult result() => CallToolResult(content: [TextContent(text: jsonEncode(state()))]);
    void tool(String name, String description, String? Function(Map<String, dynamic>) line,
        [Map<String, Object> properties = const {}]) {
      server.addTool(
        name: name,
        description: description,
        inputSchema: {'type': 'object', 'properties': properties},
        handler: (args) async {
          final l = line(args);
          if (l != null) _proc.stdin.writeln(l);
          return result();
        },
      );
    }

    String? which(Map<String, dynamic> a) {
      final t = a['transmitter'];
      return const ['a', 'b', 'c'].contains(t) ? t as String : null;
    }

    const transmitter = {'type': 'string'};
    tool('sv.state', 'The vessel, as the resource shows it', (_) => null);
    tool('sv.reset', 'Reset a closed feed', (_) => 'reset');
    tool('sv.return', 'Return a voted-out transmitter to the vote', (a) {
      final t = which(a);
      return t == null ? null : 'return $t';
    }, const {'transmitter': transmitter});
    tool('sv.drift', 'Stand-in: a transmitter reads off by so many tenths of a bar', (a) {
      final t = which(a);
      return t == null ? null : 'drift $t ${(a['tenths'] as num?)?.toInt() ?? 0}';
    }, const {
      'transmitter': transmitter,
      'tenths': {'type': 'integer'},
    });
    tool('sv.pressure', 'Stand-in: the vessel pressure in tenths of a bar', (a) {
      final p = (a['tenths'] as num?)?.toInt();
      return p == null ? null : 'pressure $p';
    }, const {
      'tenths': {'type': 'integer'},
    });
  }
}
