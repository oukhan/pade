# Changelog

All notable changes to this project will be documented in this file.

Format follows [Keep a Changelog](https://keepachangelog.com/).

## [Unreleased]

### Added
- `nutmeg.parse_plots()` and `ngspice.results_reader.read_raw_plots()`:
  read EVERY plot in a rawfile, not only the last. A `.noise` analysis
  writes two plots — the per-frequency spectral densities first, the
  integrated totals last — so the spectrum was previously unreachable.
- Exact netlist writers: `pade.backends.ngspice.exact_writer.ExactNetlistWriter`
  and `pade.backends.xyce.exact_writer.ExactNetlistWriter`. They write an
  ORDERED item sequence (raw `Statement`s, typed statements, subcircuit
  definitions from text, named instances) with no header, blank lines,
  section comments, hoisting, value re-formatting (a float is `repr`) or
  trailing options, ending `.end\n`. `pade.core.exact.ExactTestbench`
  carries that order through a `prepare(cell, statements)` path. Tests in
  `tests/exact/` rebuild eight real decks byte for byte.
- Exact writers: a TRAILER after `.end` -- `ExactTestbench(trailer=)` /
  `set_trailer()`, or `generate_netlist(..., trailer=)` /
  `write_netlist(..., trailer=)` for an item sequence -- written verbatim
  (a repeat run's comment that changes a deck's text, and so its cache
  key, while nothing simulated changes). Comment and blank lines only,
  ending with a newline (`pade.core.exact.check_trailer`): a card after
  `.end` is never read, so it is refused rather than written as if live.
- `ExactTestbench.remove(item)`: takes an item out of the deck; an
  instance is also disconnected and dropped from the subcells, so its
  name is free again (a deck built without one of its sources).
- `ngspice.netlist_reader.load_subckt_text(text, name=None)`: a
  `TextNetlistCell` class whose definition is the given text, verbatim,
  under its own name (no parameter-encoded renaming). The stock writers
  are unchanged.

### Changed
- `nutmeg` cuts a rawfile into plots by MEASURING each section from its
  own `No. Points` x `No. Variables` header rather than splitting on
  `b'Title:'`. A binary payload is arbitrary little-endian float64 bytes
  and can contain that sequence by chance; the old split was unsound for
  multi-plot binary files. `parse_file()` still returns the last plot,
  unchanged, so every existing caller is unaffected.

## [0.1.0] — 2026-02-13

First public release.

### Added
- Hierarchical schematic model: `Cell`, `Terminal`, `Net`, `Parameter`, `Testbench`
- Layout engine: `LayoutCell`, `Shape`, `Layer`, `Ref`, `Pin`, `Transform`
- L-shaped and jogged metal router with net-aware connectivity
- Schematic–layout integration: `check_connectivity()`, `check_shorts()`
- GDS export/import via gdstk
- Magic `.mag` layout export
- NGspice simulation backend (netlist writer, simulator, results reader)
- Spectre simulation backend (netlist writer)
- Ideal component library (`stdlib`): `V`, `R`, `C`, `L`, `I`, `B`
- Statement classes: `Analysis`, `Save`, `Include`, `IC`, `Options`
- `_post_register()` hook in `Cell` and `LayoutCell` for deferred initialization
- SKY130 example project with PDK configuration, primitives, digital cells
- `pex_enabled` decorator for transparent PEX netlist switching
- Two tutorials: Core PADE, Sigma-Delta Modulator design flow
- DevContainer with all open-source EDA tools and SKY130 PDK
