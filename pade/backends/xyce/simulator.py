"""
Xyce simulator interface.
"""

from typing import Optional, Union

import subprocess
import time
from pathlib import Path
from pade.backends.base import Simulator
from pade.backends.xyce.netlist_writer import XyceNetlistWriter
from pade.core.cell import Cell
from pade.statement import Statement
from pade.logging import logger


class XyceSimulator(Simulator):
    """
    Runs Xyce simulations.

    Args:
        output_dir: Root directory for simulation outputs.
        simulator_path: Xyce executable (name on PATH or absolute path).
        command_prefix: Tokens prepended to the command, e.g.
            ['mpirun', '-np', '4'] for parallel Xyce.
        command_options: Default extra command line options.
        ascii_output: Emit ASCII rawfiles (-a). False produces binary
            rawfiles (smaller/faster; read_raw handles both formats).

    Example:
        simulator = XyceSimulator(output_dir='./sim')
        raw_path = simulator.simulate(tb, statements, 'run1')
    """

    def __init__(self,
                 output_dir: Union[str, Path],
                 simulator_path: str = 'Xyce',
                 command_prefix: Optional[list[str]] = None,
                 command_options: Optional[list[str]] = None,
                 global_nets: str = '0',
                 ascii_output: bool = True):
        self.output_dir = Path(output_dir)
        self.simulator_path = simulator_path
        self.command_prefix = command_prefix or []
        self.command_options = command_options or []
        self.ascii_output = ascii_output
        self.writer = XyceNetlistWriter(global_nets=global_nets)

    def prepare(self, cell: Cell, statements: list[Statement],
                identifier: str) -> tuple[Path, Path, Path]:
        """Write netlist and prepare output paths."""
        sim_dir = self.output_dir / identifier
        sim_dir.mkdir(parents=True, exist_ok=True)
        netlist_path = self.writer.write_netlist(cell, sim_dir, statements)
        logger.info(f'Netlist written to {netlist_path}')
        raw_file = sim_dir / 'output.raw'
        stdout_file = sim_dir / 'xyce.out'
        return netlist_path, raw_file, stdout_file

    def simulate(self,
                 cell: Cell,
                 statements: list[Statement],
                 identifier: str,
                 extra_options: Optional[list[str]] = None,
                 show_output: bool = True) -> Path:
        """Run Xyce simulation. Returns path to raw output file."""
        netlist_path, raw_file, stdout_file = self.prepare(cell, statements, identifier)
        success = self.run(netlist_path, raw_file, stdout_file=stdout_file,
                           extra_options=extra_options, show_output=show_output)
        if success:
            return raw_file
        raise RuntimeError('Xyce simulation failed')

    def run(self,
            netlist_path: Union[str, Path],
            raw_file: Union[str, Path],
            stdout_file: Union[str, Optional[Path]] = None,
            extra_options: Optional[list[str]] = None,
            show_output: bool = True) -> bool:
        """
        Run Xyce on existing netlist.

        Args:
            netlist_path: Path to netlist file
            raw_file: Path to raw output file
            stdout_file: File to write stdout
            extra_options: Additional CLI options
            show_output: Show live output

        Returns:
            True if successful
        """
        # Resolve before running: the process cwd is the netlist dir, so
        # relative paths would otherwise land in the wrong place.
        netlist_path = Path(netlist_path).resolve()
        raw_file = Path(raw_file).resolve()
        raw_file.parent.mkdir(parents=True, exist_ok=True)

        # -r <file>: rawfile output (all solution variables, no .PRINT needed)
        # -a: ASCII rawfile (pairs with results_reader.read_raw)
        cmd = [*self.command_prefix, self.simulator_path,
               '-quiet', '-r', str(raw_file)]
        if self.ascii_output:
            cmd.append('-a')
        cmd.extend(self.command_options)
        if extra_options:
            cmd.extend(extra_options)
        cmd.append(str(netlist_path))

        logger.info(f'Running: {" ".join(cmd)}')

        start_time = time.time()

        stdout_file = Path(stdout_file) if stdout_file else None
        f_out = open(stdout_file, 'w') if stdout_file else None

        try:
            # cwd = netlist dir so Xyce auxiliary files (*.log) stay in the sim dir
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

        if returncode != 0 or not raw_file.exists():
            logger.error(f'Xyce failed after {elapsed:.1f}s')
            if stdout_file and stdout_file.exists():
                logger.error(f'See {stdout_file} for details')
            return False

        logger.info(f'Xyce complete in {elapsed:.1f}s')
        return True
