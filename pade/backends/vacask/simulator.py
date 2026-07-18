"""
VACASK simulator interface.
"""

from typing import Optional, Union

import subprocess
import time
from pathlib import Path
from pade.backends.base import Simulator
from pade.backends.vacask.netlist_writer import VacaskNetlistWriter
from pade.core.cell import Cell
from pade.statement import Statement, Analysis
from pade.logging import logger


class VacaskSimulator(Simulator):
    """
    Runs VACASK simulations.

    Each VACASK analysis writes its results to <analysis_name>.raw in the
    simulation directory. With a single Analysis statement prepare() returns
    that rawfile path; with several it returns the simulation directory
    (results_reader.read_raw accepts both).

    Args:
        output_dir: Root directory for simulation outputs.
        simulator_path: VACASK executable (name on PATH or absolute path).
        command_options: Default extra command line options.

    Example:
        simulator = VacaskSimulator(output_dir='./sim')
        raw_path = simulator.simulate(tb, statements, 'run1')
    """

    def __init__(self,
                 output_dir: Union[str, Path],
                 simulator_path: str = 'vacask',
                 command_options: Optional[list[str]] = None,
                 global_nets: str = '0'):
        self.output_dir = Path(output_dir)
        self.simulator_path = simulator_path
        self.command_options = command_options or []
        self.writer = VacaskNetlistWriter(global_nets=global_nets)

    def prepare(self, cell: Cell, statements: list[Statement],
                identifier: str) -> tuple[Path, Path, Path]:
        """Write netlist and prepare output paths."""
        sim_dir = self.output_dir / identifier
        sim_dir.mkdir(parents=True, exist_ok=True)
        netlist_path = self.writer.write_netlist(cell, sim_dir, statements)
        logger.info(f'Netlist written to {netlist_path}')
        analyses = [s for s in statements if isinstance(s, Analysis)]
        if len(analyses) == 1:
            output_path = sim_dir / f'{analyses[0].name}.raw'
        else:
            output_path = sim_dir
        stdout_file = sim_dir / 'vacask.out'
        return netlist_path, output_path, stdout_file

    def simulate(self,
                 cell: Cell,
                 statements: list[Statement],
                 identifier: str,
                 extra_options: Optional[list[str]] = None,
                 show_output: bool = True) -> Path:
        """Run VACASK simulation. Returns rawfile path (or sim dir if several)."""
        netlist_path, output_path, stdout_file = self.prepare(cell, statements, identifier)
        success = self.run(netlist_path, output_path, stdout_file=stdout_file,
                           extra_options=extra_options, show_output=show_output)
        if success:
            return output_path
        raise RuntimeError('VACASK simulation failed')

    def run(self,
            netlist_path: Union[str, Path],
            output_path: Union[str, Path],
            stdout_file: Union[str, Optional[Path]] = None,
            extra_options: Optional[list[str]] = None,
            show_output: bool = True) -> bool:
        """
        Run VACASK on existing netlist.

        Args:
            netlist_path: Path to netlist file
            output_path: Expected rawfile path (or the sim dir for several)
            stdout_file: File to write stdout
            extra_options: Additional CLI options
            show_output: Show live output

        Returns:
            True if successful
        """
        # Resolve before running: the process cwd is the netlist dir (VACASK
        # writes rawfiles into its cwd), so relative paths would otherwise
        # land in the wrong place.
        netlist_path = Path(netlist_path).resolve()
        output_path = Path(output_path).resolve()

        cmd = [self.simulator_path, *self.command_options]
        if extra_options:
            cmd.extend(extra_options)
        cmd.append(str(netlist_path))

        logger.info(f'Running: {" ".join(cmd)}')

        start_time = time.time()

        stdout_file = Path(stdout_file) if stdout_file else None
        f_out = open(stdout_file, 'w') if stdout_file else None

        try:
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                cwd=netlist_path.parent,
            )

            current_line = ''
            while True:
                char = process.stdout.read(1)
                if not char:
                    break

                if f_out:
                    f_out.write(char)
                    f_out.flush()

                if show_output:
                    if char == '\n':
                        print('\r' + ' ' * min(len(current_line), 80) + '\r', end='', flush=True)
                        current_line = ''
                    elif char == '\r':
                        current_line = ''
                        print('\r', end='', flush=True)
                    else:
                        current_line += char
                        display = current_line[-80:] if len(current_line) > 80 else current_line
                        print(f'\r{display}', end='', flush=True)

            process.wait()
            returncode = process.returncode

            if show_output and current_line:
                print('\r' + ' ' * min(len(current_line), 80) + '\r', end='', flush=True)

        finally:
            if f_out:
                f_out.close()

        elapsed = time.time() - start_time

        # VACASK deletes rawfiles on analysis errors (strictoutput default),
        # so a missing rawfile is a reliable failure signal even on exit 0.
        if output_path.is_dir():
            produced = any(output_path.glob('*.raw'))
        else:
            produced = output_path.exists()

        if returncode != 0 or not produced:
            logger.error(f'VACASK failed after {elapsed:.1f}s')
            if stdout_file and stdout_file.exists():
                logger.error(f'See {stdout_file} for details')
            return False

        logger.info(f'VACASK complete in {elapsed:.1f}s')
        return True
