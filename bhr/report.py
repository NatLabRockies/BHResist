"""Thermal resistances and hydraulics for one operating point."""

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class UTubeHydraulics:
    """Reynolds number in one U-tube and pressure loss across the borehole, straight legs only."""

    reynolds_number: float
    pressure_loss_kpa: float


@dataclass(frozen=True)
class CoaxialHydraulics:
    """The inner pipe and annulus carry the same flow in series."""

    inner_pipe_reynolds_number: float
    annulus_reynolds_number: float
    inner_pipe_pressure_loss_kpa: float
    annulus_pressure_loss_kpa: float

    @property
    def pressure_loss_kpa(self) -> float:
        return self.inner_pipe_pressure_loss_kpa + self.annulus_pressure_loss_kpa


@dataclass(frozen=True)
class Contributions:
    """Only these four terms add up to effective borehole resistance."""

    convection: float
    pipe_conduction: float
    grout: float
    axial_correction: float


@dataclass(frozen=True)
class Totals:
    local: float
    effective: float


@dataclass(frozen=True)
class Network:
    internal: float
    flow_parameter: float


@dataclass(frozen=True)
class SingleUNetwork(Network):
    direct_coupling: float | None
    leg_to_wall: float


@dataclass(frozen=True)
class ParallelDoubleUNetwork(Network):
    """Parallel double U-tube thermal network evaluated at half the total flow per U-tube."""


@dataclass(frozen=True)
class SeriesDoubleUNetwork(Network):
    """Series U-tubes also exchange heat through the internal resistance of the other inlet arrangement."""

    other_arrangement_internal: float


@dataclass(frozen=True)
class CoaxialNetwork(Network):
    """Coaxial thermal network with internal resistance between the inner pipe fluid and the annulus."""


@dataclass(frozen=True)
class PerLeg:
    convection: float
    pipe_conduction: float
    fluid_pipe: float


@dataclass(frozen=True)
class CoaxialBranches:
    """Individual resistances in the two branches of the coaxial network."""

    inner_fluid_convection: float
    inner_pipe_conduction: float
    annulus_inner_convection: float
    annulus_outer_convection: float
    outer_pipe_conduction: float
    grout: float

    @property
    def internal(self) -> float:
        # Grundmann (2016), Eq. 4.4
        return sum((self.inner_fluid_convection, self.inner_pipe_conduction, self.annulus_inner_convection))

    @property
    def outer_fluid_pipe(self) -> float:
        return self.annulus_outer_convection + self.outer_pipe_conduction

    @property
    def local(self) -> float:
        # Grundmann (2016), Eq. 4.5
        return sum((self.annulus_outer_convection, self.outer_pipe_conduction, self.grout))

    @property
    def annulus_convection_sum(self) -> float:
        return self.annulus_inner_convection + self.annulus_outer_convection

    @property
    def series(self) -> float:
        return self.internal + self.local


@dataclass(frozen=True)
class ResistanceReport:
    """Breakdown of one solution. Temperatures are in °C and flows in kg/s."""

    temperature_c: float
    mass_flow_rate_kg_s: float
    circuit_mass_flow_rate_kg_s: float
    hydraulics: UTubeHydraulics | CoaxialHydraulics
    contributions: Contributions
    totals: Totals
    network: Network
    per_leg: PerLeg | None = None
    coaxial: CoaxialBranches | None = None
    resistance_unit: str = "m·K/W"

    def to_dict(self) -> dict:
        """Include branch subtotals and omit inapplicable geometry fields."""
        result = {key: value for key, value in asdict(self).items() if value is not None}
        if isinstance(self.hydraulics, CoaxialHydraulics):
            result["hydraulics"]["pressure_loss_kpa"] = self.hydraulics.pressure_loss_kpa
        if self.coaxial:
            # Grout is already in the additive breakdown.
            result["coaxial"].pop("grout")
            result["coaxial"].update(
                outer_fluid_pipe=self.coaxial.outer_fluid_pipe,
                annulus_convection_sum=self.coaxial.annulus_convection_sum,
                series=self.coaxial.series,
            )
        return result
