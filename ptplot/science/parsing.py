"""Argument parsing for command-line use of PTPlot."""

import argparse
import typing as tp

from ptplot.science import const
from ptplot.science.noise import DEFAULT_NOISE_EB, DEFAULT_NOISE_GB
from ptplot.science.spectrum.engine import Engine
from ptplot.science.spectrum.engines import ENGINE_SHORT_NAMES

__all__ = ["PTPlotParser", "engine_arg"]


def engine_arg(value: str) -> Engine:
    """Convert a command-line argument to an Engine.

    Both the short names, such as "BPL2020", and the internal names, such as "bpl-2020", are accepted.
    The comparison is case-insensitive.
    """
    value_lower = value.lower()
    for engine, short_name in ENGINE_SHORT_NAMES.items():
        if value_lower in (engine.value, short_name.lower()):
            return engine
    raise argparse.ArgumentTypeError(
        f"Invalid engine: {value}. Valid engines are: {', '.join(ENGINE_SHORT_NAMES.values())}."
    )


class PTPlotParser(argparse.ArgumentParser):
    """Argument parser for command-line use of PTPlot."""

    def __init__(
            self,
            *args: tp.Any,
            v_wall_alpha_beta_tilde: bool = True,
            Tstar_gstar: bool = True,
            noise: bool = False,
            engine: bool = False,
            engines: bool = False,
            **kwargs: tp.Any) -> None:
        """Create the argument parser.

        :param engine: Add an argument for choosing a single engine
        :param engines: Add an argument for choosing one or more engines, defaulting to all of them
        """
        if "formatter_class" not in kwargs:
            kwargs["formatter_class"] = argparse.ArgumentDefaultsHelpFormatter
        super().__init__(*args, **kwargs)
        if v_wall_alpha_beta_tilde:
            self.add_argument(
                "-v_wall", "--v_wall", "-vw", "--vw", type=float, default=const.DEFAULT_V_WALL,
                help=const.V_WALL_NAME
            )
            self.add_argument(
                "-alpha", "--alpha", type=float, default=const.DEFAULT_ALPHA_N,
                help=const.ALPHA_N_NAME
            )
            self.add_argument(
                "-beta_tilde", "--beta_tilde", type=float, default=const.DEFAULT_BETA_TILDE,
                help=const.BETA_TILDE_NAME
            )
        if Tstar_gstar:
            self.add_argument(
                "-Tstar", "--Tstar", type=float, default=const.DEFAULT_T_STAR,
                help=const.T_STAR_NAME
            )
            self.add_argument(
                "-gstar", "--gstar", type=float, default=const.DEFAULT_G_STAR,
                help=const.G_STAR_NAME
            )
        if noise:
            self.add_argument(
                "-obs_years", "--obs_years",
                type=float,
                default=const.DEFAULT_OBS_YEARS,
                help="mission duration in years"
            )
            self.add_argument(
                "--noise_eb",
                action=argparse.BooleanOptionalAction,
                default=DEFAULT_NOISE_EB,
                help="include the extragalactic compact binary noise"
            )
            self.add_argument(
                "--noise_gb",
                action=argparse.BooleanOptionalAction,
                default=DEFAULT_NOISE_GB,
                help="include the galactic compact binary noise"
            )
        if engine or engines:
            self.add_argument(
                "-engine", "--engine", "-ps", "--ps",
                type=engine_arg,
                choices=list(Engine),
                default=Engine.engines(strong=False) if engines else Engine.DEFAULT,
                nargs="+" if engines else None,
                help="Method(s) for computing the power spectrum" if engines
                else "Method for computing the power spectrum"
            )
