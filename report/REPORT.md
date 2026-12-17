# dfn–GEOS Workbench — run report

*Runs:* 96 over *32* decks.

## Per-family pass rates

| family | pass | attempts | total | pass/attempt | statuses |
|---|---:|---:|---:|---:|---|
| builtin | 30 | 32 | 32 | 93.8% | pass=30, fail=1, timeout=1 |
| marmot | 11 | 14 | 32 | 78.6% | blocked-unsupported=18, pass=11, fail=3 |
| mfront | 6 | 14 | 32 | 42.9% | blocked-unsupported=18, fail=8, pass=6 |

_attempts = total minus the up-front blocks (fluid-only, missing data); pass/attempt is the honest rate._

## Root-cause categories

| category | count |
|---|---:|
| pass | 47 |
| incompatible-physics | 36 |
| solver-failure | 8 |
| adapter-crash | 2 |
| geos-crash | 2 |
| mesh-error | 1 |

## Unexplained non-passes (defects): 9

| sample | family | status | stage | excerpt |
|---|---|---|---|---|
| efemFractureMechanics/Sneddon_embeddedFracShapes_smoke.xml | mfront | fail | solver | Convergence not achieved. ***** Error ***** LOCATION: /work/GEOS/src/coreComponents/physicsSolvers/PhysicsSolverBase.cpp |
| hydraulicFracturing/kgdEdgeBased_C3D6_smoke.xml | mfront | fail | solver | Convergence not achieved. ***** Error ***** LOCATION: /work/GEOS/src/coreComponents/physicsSolvers/PhysicsSolverBase.cpp |
| poromechanicsFractures/EDFM/PoroElastic_efem-edfm_inclinedFrac_smoke.xml | mfront | fail | solver | Convergence not achieved. ***** Error ***** LOCATION: /work/GEOS/src/coreComponents/physicsSolvers/PhysicsSolverBase.cpp |
| poromechanics/PoroDelftEggWellbore_smoke.xml | mfront | fail | solver | Convergence not achieved. ***** Error ***** LOCATION: /work/GEOS/src/coreComponents/physicsSolvers/PhysicsSolverBase.cpp |
| thermoPoromechanicsFractures/ThermoPoroElastic_conforming_smoke.xml | mfront | fail | solver |   Attempt:  0, ConfigurationIter:  0, NewtonIter:  1 ***** Error ***** LOCATION: /work/GEOS/src/coreComponents/constitut |
| wellbore/CasedThermoElasticWellbore_smoke.xml | marmot | fail | solver |   Attempt:  0, ConfigurationIter:  0, NewtonIter:  0 ***** Error ***** Rank 0 ***** Message from before signal error out |
| thermoPoromechanicsFractures/ThermoPoroElastic_conforming_smoke.xml | marmot | fail | solver | Convergence not achieved. ***** Error ***** LOCATION: /work/GEOS/src/coreComponents/physicsSolvers/PhysicsSolverBase.cpp |
| wellbore/CasedThermoElasticWellbore_smoke.xml | mfront | fail | solver |   Attempt:  0, ConfigurationIter:  0, NewtonIter:  0 ***** Error ***** Rank 0 ***** Message from before signal error out |
| thermoPoromechanics/ThermoPoroElastic_consolidation_smoke_fim.xml | mfront | fail | solver | Convergence not achieved. ***** Error ***** LOCATION: /work/GEOS/src/coreComponents/physicsSolvers/PhysicsSolverBase.cpp |

## Compatibility matrix (sample × family)

| sample | builtin | marmot | mfront |
|---|---|---|---|
| compositionalMultiphaseFlow/benchmarks/buckleyLeverettProblem/buckleyLeverett_smoke.xml | PASS | N/A·phys | N/A·phys |
| compositionalMultiphaseWell/dome_kvalue_smoke.xml | FAIL | N/A·phys | N/A·phys |
| constitutiveDriver/triaxialDriver_ModifiedCamClay.xml | PASS | PASS | PASS |
| efemFractureMechanics/Sneddon_embeddedFracShapes_smoke.xml | PASS | PASS | FAIL |
| hydraulicFracturing/kgdEdgeBased_C3D6_smoke.xml | PASS | PASS | FAIL |
| immiscibleMultiphaseFlow/immiscibleTwoPhase_SPE10_layer84/immiscibleTwoPhase_SPE10_layer84_benchmark_direct.xml | PASS | N/A·phys | N/A·phys |
| inducedSeismicity/SeismicityRate_poromechanics_smoke.xml | PASS | N/A·phys | N/A·phys |
| initialization/userdefinedStress_initialization_smoke.xml | PASS | PASS | PASS |
| lagrangianContactMechanics/ALM_slippingFault_vertical_smoke.xml | PASS | FAIL | FAIL |
| materialPointMethod/singleParticle/mpm_singleParticle.xml | PASS | N/A·phys | N/A·phys |
| meshGeneration/multiBodyMeshGen_smoke.xml | PASS | PASS | PASS |
| multiphaseFlowFractures/deadOil_fractureMatrixFlow_edfm_horizontalFrac_smoke.xml | PASS | N/A·phys | N/A·phys |
| multipleMeshBodies/testMultipleBodies.xml | PASS | PASS | PASS |
| multiscalePreconditioner/singlePhaseFlow/cube_amg.xml | PASS | N/A·phys | N/A·phys |
| phaseField/benchmark/threePointsBending/PhaseFieldFracture_ThreePointsBending_smoke.xml | PASS | N/A·phys | N/A·phys |
| poromechanics/PoroDelftEggWellbore_smoke.xml | PASS | PASS | FAIL |
| poromechanicsFractures/EDFM/PoroElastic_efem-edfm_inclinedFrac_smoke.xml | PASS | PASS | FAIL |
| proppant/FlowProppantTransport2d_smoke.xml | PASS | N/A·phys | N/A·phys |
| simplePDE/hybridHexPrism_LaplaceVEM_smoke.xml | PASS | N/A·phys | N/A·phys |
| singlePhaseFlow/FieldCaseTutorial3_Thermal_smoke.xml | PASS | N/A·phys | N/A·phys |
| singlePhaseFlowFractures/impermeableFault_conforming_smoke.xml | PASS | N/A·phys | N/A·phys |
| singlePhaseReactiveTransport/ChainSerial_1DAllKinetic_smoke.xml | PASS | N/A·phys | N/A·phys |
| singlePhaseWell/staircase_single_phase_wells_3d.xml | PASS | N/A·phys | N/A·phys |
| solidMechanics/elasticHollowCylinder_isotropic_smoke.xml | PASS | PASS | PASS |
| surfaceGeneration/DryFrac_ThreeNodesPinched_HorizontalFrac.xml | PASS | PASS | PASS |
| thermalMultiphaseFlow/co2_thermal_2d_iterative.xml | PASS | N/A·phys | N/A·phys |
| thermalSinglePhaseFlowFractures/fractureMatrixThermalFlow_conforming_smoke.xml | PASS | N/A·phys | N/A·phys |
| thermoPoromechanics/ThermoPoroElastic_consolidation_smoke_fim.xml | PASS | PASS | FAIL |
| thermoPoromechanicsFractures/ThermoPoroElastic_conforming_smoke.xml | PASS | FAIL | FAIL |
| wavePropagation/elas3D_abc_smoke.xml | PASS | N/A·phys | N/A·phys |
| wellbore/CasedThermoElasticWellbore_smoke.xml | PASS | FAIL | FAIL |
| wellboreECP/singlePhaseFlow/level01/ECP_Wellbore_cpu.xml | TIME | N/A·phys | N/A·phys |

## Per-case detail

| sample | family | model | status | rc | s | stage | outputs |
|---|---|---|---|---:|---:|---|---:|
| compositionalMultiphaseFlow/benchmarks/buckleyLeverettProblem/buckleyLeverett_smoke.xml | builtin | builtin | pass | 0 | 11.76 | postprocess | 3 |
| compositionalMultiphaseFlow/benchmarks/buckleyLeverettProblem/buckleyLeverett_smoke.xml | marmot | LinearElastic | blocked-unsupported | -3 | 2.18 |  | 0 |
| compositionalMultiphaseFlow/benchmarks/buckleyLeverettProblem/buckleyLeverett_smoke.xml | mfront | mfront | blocked-unsupported | -3 | 2.15 |  | 0 |
| compositionalMultiphaseWell/dome_kvalue_smoke.xml | builtin | builtin | fail | 1 | 8.1 | model-load | 1 |
| compositionalMultiphaseWell/dome_kvalue_smoke.xml | marmot | LinearElastic | blocked-unsupported | -3 | 2.23 |  | 0 |
| compositionalMultiphaseWell/dome_kvalue_smoke.xml | mfront | mfront | blocked-unsupported | -3 | 2.24 |  | 0 |
| constitutiveDriver/triaxialDriver_ModifiedCamClay.xml | builtin | builtin | pass | 0 | 6.1 | postprocess | 1 |
| constitutiveDriver/triaxialDriver_ModifiedCamClay.xml | marmot | LinearElastic | pass | 0 | 6.06 | postprocess | 1 |
| constitutiveDriver/triaxialDriver_ModifiedCamClay.xml | mfront | mfront | pass | 0 | 3.94 | postprocess | 1 |
| efemFractureMechanics/Sneddon_embeddedFracShapes_smoke.xml | builtin | builtin | pass | 0 | 6.95 | postprocess | 5 |
| efemFractureMechanics/Sneddon_embeddedFracShapes_smoke.xml | marmot | LinearElastic | pass | 0 | 6.64 | postprocess | 5 |
| efemFractureMechanics/Sneddon_embeddedFracShapes_smoke.xml | mfront | mfront | fail | 1 | 6.52 | solver | 0 |
| hydraulicFracturing/kgdEdgeBased_C3D6_smoke.xml | builtin | builtin | pass | 0 | 66.7 | postprocess | 5 |
| hydraulicFracturing/kgdEdgeBased_C3D6_smoke.xml | marmot | LinearElastic | pass | 0 | 47.22 | postprocess | 5 |
| hydraulicFracturing/kgdEdgeBased_C3D6_smoke.xml | mfront | mfront | fail | 1 | 24.82 | solver | 0 |
| immiscibleMultiphaseFlow/immiscibleTwoPhase_SPE10_layer84/immiscibleTwoPhase_SPE10_layer84_benchmark_direct.xml | builtin | builtin | pass | 0 | 227.86 | postprocess | 4 |
| immiscibleMultiphaseFlow/immiscibleTwoPhase_SPE10_layer84/immiscibleTwoPhase_SPE10_layer84_benchmark_direct.xml | marmot | LinearElastic | blocked-unsupported | -3 | 0.0 |  | 0 |
| immiscibleMultiphaseFlow/immiscibleTwoPhase_SPE10_layer84/immiscibleTwoPhase_SPE10_layer84_benchmark_direct.xml | mfront | mfront | blocked-unsupported | -3 | 0.0 |  | 0 |
| inducedSeismicity/SeismicityRate_poromechanics_smoke.xml | builtin | builtin | pass | 0 | 58.98 | postprocess | 32 |
| inducedSeismicity/SeismicityRate_poromechanics_smoke.xml | marmot | LinearElastic | blocked-unsupported | -3 | 0.0 |  | 0 |
| inducedSeismicity/SeismicityRate_poromechanics_smoke.xml | mfront | mfront | blocked-unsupported | -3 | 0.0 |  | 0 |
| initialization/userdefinedStress_initialization_smoke.xml | builtin | builtin | pass | 0 | 5.52 | postprocess | 3 |
| initialization/userdefinedStress_initialization_smoke.xml | marmot | LinearElastic | pass | 0 | 5.38 | postprocess | 3 |
| initialization/userdefinedStress_initialization_smoke.xml | mfront | mfront | pass | 0 | 5.1 | postprocess | 3 |
| lagrangianContactMechanics/ALM_slippingFault_vertical_smoke.xml | builtin | builtin | pass | 0 | 15.87 | postprocess | 28 |
| lagrangianContactMechanics/ALM_slippingFault_vertical_smoke.xml | marmot | LinearElastic | fail | 1 | 3.56 | solver | 5 |
| lagrangianContactMechanics/ALM_slippingFault_vertical_smoke.xml | mfront | mfront | fail | 1 | 4.05 | solver | 5 |
| materialPointMethod/singleParticle/mpm_singleParticle.xml | builtin | builtin | pass | 0 | 6.27 | postprocess | 25 |
| materialPointMethod/singleParticle/mpm_singleParticle.xml | marmot | LinearElastic | blocked-unsupported | -3 | 2.3 |  | 0 |
| materialPointMethod/singleParticle/mpm_singleParticle.xml | mfront | mfront | blocked-unsupported | -3 | 0.0 |  | 0 |
| meshGeneration/multiBodyMeshGen_smoke.xml | builtin | builtin | pass | 0 | 6.62 | postprocess | 5 |
| meshGeneration/multiBodyMeshGen_smoke.xml | marmot | LinearElastic | pass | 0 | 6.11 | postprocess | 5 |
| meshGeneration/multiBodyMeshGen_smoke.xml | mfront | mfront | pass | 0 | 6.44 | postprocess | 5 |
| multiphaseFlowFractures/deadOil_fractureMatrixFlow_edfm_horizontalFrac_smoke.xml | builtin | builtin | pass | 0 | 51.59 | postprocess | 23 |
| multiphaseFlowFractures/deadOil_fractureMatrixFlow_edfm_horizontalFrac_smoke.xml | marmot | LinearElastic | blocked-unsupported | -3 | 0.0 |  | 0 |
| multiphaseFlowFractures/deadOil_fractureMatrixFlow_edfm_horizontalFrac_smoke.xml | mfront | mfront | blocked-unsupported | -3 | 0.01 |  | 0 |
| multipleMeshBodies/testMultipleBodies.xml | builtin | builtin | pass | 0 | 6.02 | postprocess | 7 |
| multipleMeshBodies/testMultipleBodies.xml | marmot | LinearElastic | pass | 0 | 5.91 | postprocess | 7 |
| multipleMeshBodies/testMultipleBodies.xml | mfront | mfront | pass | 0 | 6.2 | postprocess | 7 |
| multiscalePreconditioner/singlePhaseFlow/cube_amg.xml | builtin | builtin | pass | 0 | 13.21 | postprocess | 12 |
| multiscalePreconditioner/singlePhaseFlow/cube_amg.xml | marmot | LinearElastic | blocked-unsupported | -3 | 0.0 |  | 0 |
| multiscalePreconditioner/singlePhaseFlow/cube_amg.xml | mfront | mfront | blocked-unsupported | -3 | 0.0 |  | 0 |
| phaseField/benchmark/threePointsBending/PhaseFieldFracture_ThreePointsBending_smoke.xml | builtin | builtin | pass | 0 | 10.39 | postprocess | 5 |
| phaseField/benchmark/threePointsBending/PhaseFieldFracture_ThreePointsBending_smoke.xml | marmot | LinearElastic | blocked-unsupported | -3 | 2.31 |  | 0 |
| phaseField/benchmark/threePointsBending/PhaseFieldFracture_ThreePointsBending_smoke.xml | mfront | mfront | blocked-unsupported | -3 | 0.0 |  | 0 |
| poromechanics/PoroDelftEggWellbore_smoke.xml | builtin | builtin | pass | 0 | 8.25 | postprocess | 6 |
| poromechanics/PoroDelftEggWellbore_smoke.xml | marmot | LinearElastic | pass | 0 | 7.95 | postprocess | 6 |
| poromechanics/PoroDelftEggWellbore_smoke.xml | mfront | mfront | fail | 1 | 78.24 | solver | 5 |
| poromechanicsFractures/EDFM/PoroElastic_efem-edfm_inclinedFrac_smoke.xml | builtin | builtin | pass | 0 | 11.63 | postprocess | 5 |
| poromechanicsFractures/EDFM/PoroElastic_efem-edfm_inclinedFrac_smoke.xml | marmot | LinearElastic | pass | 0 | 11.63 | postprocess | 5 |
| poromechanicsFractures/EDFM/PoroElastic_efem-edfm_inclinedFrac_smoke.xml | mfront | mfront | fail | 1 | 29.56 | solver | 3 |
| proppant/FlowProppantTransport2d_smoke.xml | builtin | builtin | pass | 0 | 31.27 | postprocess | 5 |
| proppant/FlowProppantTransport2d_smoke.xml | marmot | LinearElastic | blocked-unsupported | -3 | 2.82 |  | 0 |
| proppant/FlowProppantTransport2d_smoke.xml | mfront | mfront | blocked-unsupported | -3 | 1.11 |  | 0 |
| simplePDE/hybridHexPrism_LaplaceVEM_smoke.xml | builtin | builtin | pass | 0 | 5.07 | postprocess | 5 |
| simplePDE/hybridHexPrism_LaplaceVEM_smoke.xml | marmot | LinearElastic | blocked-unsupported | -3 | 0.0 |  | 0 |
| simplePDE/hybridHexPrism_LaplaceVEM_smoke.xml | mfront | mfront | blocked-unsupported | -3 | 0.0 |  | 0 |
| singlePhaseFlow/FieldCaseTutorial3_Thermal_smoke.xml | builtin | builtin | pass | 0 | 30.66 | postprocess | 37 |
| singlePhaseFlow/FieldCaseTutorial3_Thermal_smoke.xml | marmot | LinearElastic | blocked-unsupported | -3 | 0.01 |  | 0 |
| singlePhaseFlow/FieldCaseTutorial3_Thermal_smoke.xml | mfront | mfront | blocked-unsupported | -3 | 0.01 |  | 0 |
| singlePhaseFlowFractures/impermeableFault_conforming_smoke.xml | builtin | builtin | pass | 0 | 9.19 | postprocess | 18 |
| singlePhaseFlowFractures/impermeableFault_conforming_smoke.xml | marmot | LinearElastic | blocked-unsupported | -3 | 0.0 |  | 0 |
| singlePhaseFlowFractures/impermeableFault_conforming_smoke.xml | mfront | mfront | blocked-unsupported | -3 | 0.0 |  | 0 |
| singlePhaseReactiveTransport/ChainSerial_1DAllKinetic_smoke.xml | builtin | builtin | pass | 0 | 184.03 | postprocess | 11 |
| singlePhaseReactiveTransport/ChainSerial_1DAllKinetic_smoke.xml | marmot | LinearElastic | blocked-unsupported | -3 | 0.01 |  | 0 |
| singlePhaseReactiveTransport/ChainSerial_1DAllKinetic_smoke.xml | mfront | mfront | blocked-unsupported | -3 | 0.01 |  | 0 |
| singlePhaseWell/staircase_single_phase_wells_3d.xml | builtin | builtin | pass | 0 | 24.02 | postprocess | 9 |
| singlePhaseWell/staircase_single_phase_wells_3d.xml | marmot | LinearElastic | blocked-unsupported | -3 | 0.01 |  | 0 |
| singlePhaseWell/staircase_single_phase_wells_3d.xml | mfront | mfront | blocked-unsupported | -3 | 0.0 |  | 0 |
| solidMechanics/elasticHollowCylinder_isotropic_smoke.xml | builtin | builtin | pass | 0 | 5.41 | postprocess | 8 |
| solidMechanics/elasticHollowCylinder_isotropic_smoke.xml | marmot | LinearElastic | pass | 0 | 5.18 | postprocess | 8 |
| solidMechanics/elasticHollowCylinder_isotropic_smoke.xml | mfront | mfront | pass | 0 | 7.6 | postprocess | 8 |
| surfaceGeneration/DryFrac_ThreeNodesPinched_HorizontalFrac.xml | builtin | builtin | pass | 0 | 6.37 | postprocess | 6 |
| surfaceGeneration/DryFrac_ThreeNodesPinched_HorizontalFrac.xml | marmot | LinearElastic | pass | 0 | 4.96 | postprocess | 6 |
| surfaceGeneration/DryFrac_ThreeNodesPinched_HorizontalFrac.xml | mfront | mfront | pass | 0 | 4.98 | postprocess | 6 |
| thermalMultiphaseFlow/co2_thermal_2d_iterative.xml | builtin | builtin | pass | 0 | 17.31 | postprocess | 8 |
| thermalMultiphaseFlow/co2_thermal_2d_iterative.xml | marmot | LinearElastic | blocked-unsupported | -3 | 0.0 |  | 0 |
| thermalMultiphaseFlow/co2_thermal_2d_iterative.xml | mfront | mfront | blocked-unsupported | -3 | 0.0 |  | 0 |
| thermalSinglePhaseFlowFractures/fractureMatrixThermalFlow_conforming_smoke.xml | builtin | builtin | pass | 0 | 17.29 | postprocess | 23 |
| thermalSinglePhaseFlowFractures/fractureMatrixThermalFlow_conforming_smoke.xml | marmot | LinearElastic | blocked-unsupported | -3 | 0.0 |  | 0 |
| thermalSinglePhaseFlowFractures/fractureMatrixThermalFlow_conforming_smoke.xml | mfront | mfront | blocked-unsupported | -3 | 0.0 |  | 0 |
| thermoPoromechanics/ThermoPoroElastic_consolidation_smoke_fim.xml | builtin | builtin | pass | 0 | 200.26 | postprocess | 16 |
| thermoPoromechanics/ThermoPoroElastic_consolidation_smoke_fim.xml | marmot | LinearElastic | pass | 0 | 199.32 | postprocess | 16 |
| thermoPoromechanics/ThermoPoroElastic_consolidation_smoke_fim.xml | mfront | mfront | fail | 1 | 201.97 | solver | 4 |
| thermoPoromechanicsFractures/ThermoPoroElastic_conforming_smoke.xml | builtin | builtin | pass | 0 | 45.82 | postprocess | 23 |
| thermoPoromechanicsFractures/ThermoPoroElastic_conforming_smoke.xml | marmot | LinearElastic | fail | 1 | 80.99 | solver | 3 |
| thermoPoromechanicsFractures/ThermoPoroElastic_conforming_smoke.xml | mfront | mfront | fail | 1 | 8.67 | solver | 3 |
| wavePropagation/elas3D_abc_smoke.xml | builtin | builtin | pass | 0 | 11.91 | postprocess | 1 |
| wavePropagation/elas3D_abc_smoke.xml | marmot | LinearElastic | blocked-unsupported | -3 | 1.07 |  | 0 |
| wavePropagation/elas3D_abc_smoke.xml | mfront | mfront | blocked-unsupported | -3 | 0.01 |  | 0 |
| wellbore/CasedThermoElasticWellbore_smoke.xml | builtin | builtin | pass | 0 | 28.01 | postprocess | 34 |
| wellbore/CasedThermoElasticWellbore_smoke.xml | marmot | LinearElastic | fail | 1 | 29.76 | solver | 4 |
| wellbore/CasedThermoElasticWellbore_smoke.xml | mfront | mfront | fail | 1 | 33.91 | solver | 4 |
| wellboreECP/singlePhaseFlow/level01/ECP_Wellbore_cpu.xml | builtin | builtin | timeout | -1 | 301.61 | solver | 4 |
| wellboreECP/singlePhaseFlow/level01/ECP_Wellbore_cpu.xml | marmot | LinearElastic | blocked-unsupported | -3 | 2.13 |  | 0 |
| wellboreECP/singlePhaseFlow/level01/ECP_Wellbore_cpu.xml | mfront | mfront | blocked-unsupported | -3 | 0.01 |  | 0 |

## Baseline vs final

| metric | baseline | final | Δ |
|---|---:|---:|---:|
| runs | 96 | 96 | +0 |
| pass | 36 | 47 | +11 |
| pass rate | 37.5% | 49.0% | |
