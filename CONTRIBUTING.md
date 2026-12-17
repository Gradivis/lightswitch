# Contributing

Thanks for looking. LightSwitch is small on purpose; contributions that keep it that way are very welcome.

- **New devices**: add a driver module (see "Adding a device" in the README) with unit tests that need no hardware.
  Say which device and macOS version you tested on.
- **Other Razer boards**: the BlackWidow Elite is the only board tested. If yours works (or needs a different
  product id, matrix size or key map), an issue or pull request with the details helps everyone.
- **Before a pull request**: `scripts/test.sh` passes and `scripts/build-app.sh` builds without warnings.
- Keep pull requests focused: one change, with a short description of why.
- Write protocol code from public documentation or your own captures, and say which in the pull request.
  Please don't paste code from projects under incompatible licences.

By contributing you agree your work is released under the MIT licence in `LICENSE`.
