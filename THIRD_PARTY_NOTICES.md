# Licensing and provenance

The project's original Python integration, tests, scripts, documentation and
generic extractor-hood icon are released under the [MIT License](LICENSE).
The integration is independently authored for interoperability; it is not a
Berbel or Home Assistant official product.

## Source and assets

- The Python implementation and offline test fakes were developed for this
  repository with the owner, based on Bluetooth observations and the protocol
  facts identified in the owner's analysis of the Android app. No APK,
  decompiled Java implementation, Android resources, vendor firmware or code
  from the unrelated newer-hood integration is included.
- PROTOCOL.md records functional identifiers, byte/bit mappings, and observed
  behavior for interoperability. Source-derived claims remain distinguished
  from device-tested behavior. It does not redistribute the analyzed app.
- The generic hood pictogram at
  `custom_components/berbel_2018_ble/brand/icon.png` is original artwork drawn
  for this project, not a manufacturer's logo. Pillow was used to rasterize
  geometric shapes; no Pillow code or third-party image is included.
- The project name uses Berbel and Home Assistant descriptively to identify
  compatible equipment and software. Their trademarks and logos are not
  licensed by this project. The README links to My Home Assistant badges
  hosted by Home Assistant; those images are not bundled in the package.

## External components (not redistributed)

The runtime uses already-installed Home Assistant dependencies and the
system Bluetooth service through its public API. The package does not
include any of these projects' library or application code. They retain
their own licenses; the project's MIT license does not relicense them.

| Component | Role | Upstream license |
|---|---|---|
| [Home Assistant Core](https://github.com/home-assistant/core/blob/dev/LICENSE.md) | Host integration APIs | Apache-2.0 |
| [Bleak](https://github.com/hbldh/bleak/blob/develop/LICENSE) | BLE client | MIT |
| [dbus-fast](https://pypi.org/project/dbus-fast/) | D-Bus client/service API | MIT |
| [Voluptuous](https://github.com/alecthomas/voluptuous/blob/master/COPYING) | Config validation | BSD-3-Clause |
| [Python](https://docs.python.org/3/license.html) | Interpreter and standard library | PSF and accompanying licenses |
| [BlueZ](https://github.com/bluez/bluez) | Separate system Bluetooth service via D-Bus | GPL-2.0/LGPL-2.1, according to upstream component |
| [Pillow](https://github.com/python-pillow/Pillow/blob/main/LICENSE) | Original icon rasterization only | Upstream Pillow license |
| [actions/checkout](https://github.com/actions/checkout/blob/main/LICENSE), [actions/setup-python](https://github.com/actions/setup-python/blob/main/LICENSE), [actions/upload-artifact](https://github.com/actions/upload-artifact/blob/main/LICENSE) | CI only | MIT |

Versions and transitive dependencies are supplied by the HA installation
and CI environment, not this integration. Consult the corresponding
upstream license if redistributing those separately. HACS is an optional
external installer, not part of this package.

## Review and maintenance

The release tree and historical main-branch file lists were reviewed when
introducing the MIT license for 0.3.0. No vendored third-party source or
unlicensed vendor assets were identified. The MIT notice is included both at
the repository root and in the integration directory so HACS/manual ZIP
installs carry it. This is a practical source provenance review, not a legal
determination of third-party intellectual-property rights or contractual
restrictions; contributors must only submit material they can license.
Keep proprietary source, firmware, private captures, credentials and real
device addresses out of future commits. Historical releases and Git history
were not rewritten.
