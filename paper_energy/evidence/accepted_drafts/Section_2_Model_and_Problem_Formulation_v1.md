# 2. Electrochemical-thermal model and parameter identification problem

The forward model combines a Doyle-Fuller-Newman (DFN) electrochemical model with a lumped thermal model to describe the voltage and temperature responses of a lithium-ion cell. Parameter identification estimates selected physical parameters by comparing these predictions with observations under multiple discharge conditions.

## 2.1. Electrochemical model

The DFN model describes transport and electrochemical reactions across the negative electrode, separator, and positive electrode [2,17]. It resolves transport along the cell thickness and lithium diffusion within representative spherical particles in each electrode. Let \(x\) denote the through-thickness coordinate, \(\xi\) the radial coordinate within a particle, and \(k\in\{n,p\}\) the negative or positive electrode. For a particle of radius \(R_k\), solid-phase lithium transport is governed by

\[
\begin{aligned}
\frac{\partial c_{s,k}}{\partial t}
&=
\frac{1}{\xi^2}\frac{\partial}{\partial\xi}
\left[\xi^2 D_{s,k}(T)\frac{\partial c_{s,k}}{\partial\xi}\right],
\qquad 0<\xi<R_k,\\
\left.\frac{\partial c_{s,k}}{\partial\xi}\right|_{\xi=0}
&=0,\\
-D_{s,k}(T)\left.\frac{\partial c_{s,k}}{\partial\xi}\right|_{\xi=R_k}
&=\frac{j_k}{F}.
\end{aligned}
\tag{1}
\]

Here, \(c_{s,k}(x,\xi,t)\) is the solid-phase lithium concentration, \(D_{s,k}\) is the solid diffusivity, and \(F\) is the Faraday constant. The interfacial current density \(j_k(x,t)\) is defined per unit active surface area and is positive for lithium extraction from the solid. The boundary conditions impose symmetry at the particle center and relate the surface lithium flux to the interfacial reaction rate.

For symmetric charge transfer, the interfacial current follows the Butler-Volmer relation,

\[
\begin{aligned}
j_k
&=2j_{0,k}\sinh\!\left(\frac{F\eta_k}{2R_{\mathrm g}T}\right),\\
\eta_k
&=\phi_{s,k}-\phi_{e,k}
-U_k^{\mathrm{eq}}\!\left(\frac{c_{s,k}^{\mathrm{surf}}}{c_{s,k}^{\max}},T\right),
\end{aligned}
\tag{2}
\]

where \(j_{0,k}\) is the exchange current density, \(\eta_k\) is the reaction overpotential, \(R_{\mathrm g}\) is the universal gas constant, and \(T\) is the cell temperature in kelvin. The solid and electrolyte potentials are denoted by \(\phi_{s,k}\) and \(\phi_{e,k}\), respectively. The equilibrium electrode potential \(U_k^{\mathrm{eq}}\) is evaluated using the surface lithium concentration \(c_{s,k}^{\mathrm{surf}}=c_{s,k}(x,R_k,t)\) relative to the maximum concentration \(c_{s,k}^{\max}\). The exchange current density depends on the local electrolyte and solid surface concentrations and the prescribed temperature-dependent reaction kinetics.

The interfacial reaction couples solid diffusion to electrolyte transport and charge conservation through the volumetric source \(a_kj_k\), where \(a_k=3\varepsilon_{s,k}/R_k\) is the specific active surface area and \(\varepsilon_{s,k}\) is the active-material volume fraction. Thus, \(\varepsilon_{s,k}\) determines both the amount of active material and the available reaction area, while \(D_{s,k}\) controls the development of concentration gradients within the particles. The electrolyte concentration and the two phase potentials are obtained from the remaining DFN conservation equations [17]. These equations account for lithium transport in the electrolyte and the transfer of current between the ionic and electronic phases.

With no additional contact-resistance contribution, the terminal voltage is

\[
\widehat U(t)
=\phi_{s,p}(L,t)-\phi_{s,n}(0,t),
\tag{3}
\]

where \(x=0\) and \(x=L\) are the negative and positive current-collector interfaces of the electrode stack. The applied current supplies the electrical boundary condition, and the initial concentration profiles specify the initial electrochemical state. The standard DFN transport equations and interface conditions are evaluated using PyBaMM [18]; the numerical settings and fixed material properties are specified in Section 4.

## 2.2. Thermal model and electrochemical-thermal coupling

The cell temperature is described by a single-node energy balance, which approximates the cell as having a spatially uniform temperature. This approximation retains the effects of heat generation, thermal storage, and heat exchange with the environment while omitting internal temperature gradients. The thermal balance is written as

\[
C_{\mathrm{th}}\frac{\mathrm dT}{\mathrm dt}
=\dot Q_{\mathrm{gen}}
-G_{\mathrm{th}}\bigl(T-T_{\mathrm{amb}}\bigr),
\qquad T(0)=T_0,
\tag{4}
\]

where \(C_{\mathrm{th}}\) is the effective cell heat capacity in \(\mathrm{J\,K^{-1}}\), \(G_{\mathrm{th}}\) is the effective thermal conductance to the environment in \(\mathrm{W\,K^{-1}}\), and \(\dot Q_{\mathrm{gen}}\) is the total heat-generation rate in watts. The ambient temperature \(T_{\mathrm{amb}}\) and initial cell temperature \(T_0\) are specified separately. For fixed cell volume \(V_{\mathrm{cell}}\) and cooling area \(A_{\mathrm{cool}}\), these parameters correspond to an effective volumetric heat capacity \(C_{\mathrm{th}}/V_{\mathrm{cell}}\) and a heat-transfer coefficient \(G_{\mathrm{th}}/A_{\mathrm{cool}}\). Consequently, \(G_{\mathrm{th}}\) characterizes heat rejection under the specified cooling configuration; it does not represent the internal thermal conductivity of the cell.

Heat generation is evaluated from the electrochemical solution in accordance with the adopted energy balance [19]. It includes Ohmic losses and irreversible reaction heating. The reversible contribution is governed by the prescribed entropic coefficients and vanishes when these coefficients are set to zero. The heat-source relations and entropic coefficients are fixed as part of the model parameterization. Through Eq. (4), electrochemical losses influence the temperature response, while the resulting temperature affects the transport and reaction processes through their prescribed constitutive relations.

In particular, the solid diffusivities are expressed in terms of their values at a reference temperature:

\[
D_{s,k}(T)
=D_{s,k}^{\mathrm{ref}}
\exp\!\left[
\frac{E_{D,k}}{R_{\mathrm g}}
\left(\frac{1}{T_{\mathrm{ref}}}-\frac{1}{T}\right)
\right],
\qquad k\in\{n,p\},
\tag{5}
\]

where \(D_{s,k}^{\mathrm{ref}}\) is the reference solid diffusivity, \(E_{D,k}\) is the prescribed diffusion activation energy in \(\mathrm{J\,mol^{-1}}\), and \(T_{\mathrm{ref}}\) is the reference temperature. The reference temperature and activation energies are fixed during identification. Equation (5) recovers \(D_{s,k}^{\mathrm{ref}}\) at \(T=T_{\mathrm{ref}}\) and enables the predicted temperature to influence solid-phase transport. The electrochemical and thermal equations are therefore solved as a coupled system, producing voltage and temperature trajectories from the same model evaluation for each operating condition.

The thermal state represents the volume-averaged cell temperature under the lumped approximation. Comparing it with a surface-temperature measurement requires the surface reading to be representative of this state. This observation assumption depends on the magnitude of internal temperature gradients and must be assessed for the measurement location and operating conditions considered.

## 2.3. Identification parameters and observations

Four electrochemical parameters and two thermal parameters are selected for identification:

\[
\boldsymbol\theta
=\left[
\varepsilon_{s,n},\,
\varepsilon_{s,p},\,
D_{s,n}^{\mathrm{ref}},\,
D_{s,p}^{\mathrm{ref}},\,
C_{\mathrm{th}},\,
G_{\mathrm{th}}
\right]^{\!\top}.
\tag{6}
\]

Their definitions and units are summarized in Table 1. The electrochemical parameters determine active-material availability and solid transport, while the thermal parameters describe heat storage and heat rejection. Their joint estimation accounts for the dependence of heat generation on electrochemical behavior and the feedback of temperature on the voltage response. Particle radii, electrode geometry, porosities, maximum lithium concentrations, equilibrium-potential functions, and the remaining constitutive parameters are fixed. Their values and sources, together with the identification bounds, are reported in Section 4.

**Table 1. Parameters selected for electrochemical-thermal identification.**

| Parameter | Physical meaning | Unit |
|---|---|---|
| \(\varepsilon_{s,n}\) | Negative-electrode active-material volume fraction | Dimensionless |
| \(\varepsilon_{s,p}\) | Positive-electrode active-material volume fraction | Dimensionless |
| \(D_{s,n}^{\mathrm{ref}}\) | Negative-electrode solid diffusivity at \(T_{\mathrm{ref}}\) | \(\mathrm{m^2\,s^{-1}}\) |
| \(D_{s,p}^{\mathrm{ref}}\) | Positive-electrode solid diffusivity at \(T_{\mathrm{ref}}\) | \(\mathrm{m^2\,s^{-1}}\) |
| \(C_{\mathrm{th}}\) | Effective cell heat capacity | \(\mathrm{J\,K^{-1}}\) |
| \(G_{\mathrm{th}}\) | Effective thermal conductance to the environment | \(\mathrm{W\,K^{-1}}\) |

The admissible parameter domain incorporates both identification bounds and physical constraints:

\[
\Theta=\left\{
\boldsymbol\theta:\;
\begin{aligned}
&\boldsymbol\theta^{\mathrm{lb}}\leq\boldsymbol\theta\leq\boldsymbol\theta^{\mathrm{ub}},\\
&\theta_i>0\; (i=1,\ldots,6),\\
&
\varepsilon_{s,k}+\varepsilon_{e,k}\leq1\; (k\in\{n,p\})
\end{aligned}
\right\},
\tag{7}
\]

where the vector inequalities are componentwise, \(\boldsymbol\theta^{\mathrm{lb}}\) and \(\boldsymbol\theta^{\mathrm{ub}}\) contain the lower and upper bounds, and \(\varepsilon_{e,k}\) is the fixed electrolyte volume fraction in electrode \(k\). The final constraint ensures that the combined active-solid and electrolyte volume fractions do not exceed the electrode volume.

The identification formulation considers constant-current discharge at \(\mathcal R=\{0.5\mathrm C,1\mathrm C,2\mathrm C,3\mathrm C\}\) under a common cooling configuration. For each condition \(r\in\mathcal R\), the known quantities are the applied current \(I_r(t)\), ambient temperature \(T_{\mathrm{amb},r}(t)\), and initial electrochemical and thermal states. The observations consist of terminal voltage \(U_r^{\mathrm{obs}}(t_{r,i}^{U})\) and cell temperature \(T_r^{\mathrm{obs}}(t_{r,j}^{T})\), with \(N_{U,r}\) and \(N_{T,r}\) samples, respectively. The two responses may be recorded on different time grids. Subsequent temperature observations serve as fitting targets, while the initial thermal state and ambient temperature define the thermal inputs.

Each candidate \(\boldsymbol\theta\) is shared across all discharge conditions. A separate coupled simulation is performed for each condition to obtain \(\widehat U_r(t;\boldsymbol\theta)\) and \(\widehat T_r(t;\boldsymbol\theta)\). In particular, sharing \(G_{\mathrm{th}}\) assumes that the cooling configuration is unchanged across the selected tests. Multiple rates expose the common parameter set to different current demands, while the two responses constrain its electrical and thermal behavior. These additional observations can strengthen parameter constraints, although small response errors alone do not establish unique physical parameter recovery [9].

## 2.4. Multiobjective parameter identification formulation

For each discharge condition, the discrepancies between simulated and observed responses are quantified by the root-mean-square errors (RMSEs):

\[
\begin{aligned}
E_{U,r}(\boldsymbol\theta)
&=\sqrt{\frac{1}{N_{U,r}}
\sum_{i=1}^{N_{U,r}}
\left[\widehat U_r(t_{r,i}^{U};\boldsymbol\theta)
-U_r^{\mathrm{obs}}(t_{r,i}^{U})\right]^2},\\
E_{T,r}(\boldsymbol\theta)
&=\sqrt{\frac{1}{N_{T,r}}
\sum_{j=1}^{N_{T,r}}
\left[\widehat T_r(t_{r,j}^{T};\boldsymbol\theta)
-T_r^{\mathrm{obs}}(t_{r,j}^{T})\right]^2}.
\end{aligned}
\tag{8}
\]

The observation grids and evaluation windows are fixed before optimization. Model predictions are evaluated at the corresponding observation times within the simulated interval. A complete objective pair is recorded only when all required voltage and temperature samples are covered and the residuals are finite. Simulations that fail or terminate before covering the prescribed windows are recorded as unsuccessful evaluations; their missing errors are not replaced by artificial objective values.

The voltage and temperature errors are averaged separately over the discharge conditions:

\[
F_U(\boldsymbol\theta)
=\frac{1}{|\mathcal R|}\sum_{r\in\mathcal R}E_{U,r}(\boldsymbol\theta),
\qquad
F_T(\boldsymbol\theta)
=\frac{1}{|\mathcal R|}\sum_{r\in\mathcal R}E_{T,r}(\boldsymbol\theta).
\tag{9}
\]

This aggregation assigns equal weight to each discharge condition, irrespective of its number of samples. The units of \(F_U\) and \(F_T\) are volts and kelvin, respectively. The temperature objective measures prediction error relative to the observed temperature trajectory. Although evaluated separately, the two objectives remain coupled through the shared parameters and electrochemical-thermal dynamics.

Let \(\Theta_{\mathrm{eval}}\subseteq\Theta\) denote the parameter vectors for which the model provides admissible, finite responses over all prescribed observation grids, so that both objectives are defined. This evaluation domain is assessed through simulation. The identification problem is formulated as

\[
\min_{\boldsymbol\theta\in\Theta_{\mathrm{eval}}}
\boldsymbol F(\boldsymbol\theta)
=\begin{bmatrix}
F_U(\boldsymbol\theta)\\
F_T(\boldsymbol\theta)
\end{bmatrix}.
\tag{10}
\]

Retaining separate objectives preserves information about the accuracy of each response and any fitting trade-offs, without fixing a single relative weighting at the problem-definition stage. For two candidates with valid objective pairs, \(\boldsymbol\theta^a\) dominates \(\boldsymbol\theta^b\) if \(F_U(\boldsymbol\theta^a)\leq F_U(\boldsymbol\theta^b)\) and \(F_T(\boldsymbol\theta^a)\leq F_T(\boldsymbol\theta^b)\), with at least one strict inequality. The optimization seeks an approximation to the Pareto set, retaining parameter vectors that are not dominated by other evaluated candidates.

Evaluating a new parameter vector requires solving the coupled model under all four discharge conditions. The resulting objectives are available through simulation, while nonlinear reaction kinetics and the interactions among transport, heat generation, and heat rejection complicate the search. This motivates an optimization procedure that uses previous evaluations to select informative candidates within a limited simulation budget. Section 3 describes the LLM-informed multiobjective Bayesian optimization framework used to solve this problem.

# References cited in Section 2

The numbering below continues the existing Introduction. Only references cited in this section are listed here; the final manuscript should contain a single consolidated reference list.

[2] Doyle M, Fuller TF, Newman J. Modeling of Galvanostatic Charge and Discharge of the Lithium/Polymer/Insertion Cell. J Electrochem Soc 1993;140:1526-33. doi:10.1149/1.2221597.

[9] Laue V, Röder F, Krewer U. Practical identifiability of electrochemical P2D models for lithium-ion batteries. J Appl Electrochem 2021;51:1253-65. doi:10.1007/s10800-021-01579-5.

[17] Fuller TF, Doyle M, Newman J. Simulation and Optimization of the Dual Lithium Ion Insertion Cell. J Electrochem Soc 1994;141:1-10. doi:10.1149/1.2054684.

[18] Sulzer V, Marquis SG, Timms R, Robinson M, Chapman SJ. Python Battery Mathematical Modelling (PyBaMM). J Open Res Softw 2021;9:14. doi:10.5334/jors.309.

[19] Bernardi D, Pawlikowski E, Newman J. A General Energy Balance for Battery Systems. J Electrochem Soc 1985;132:5-12. doi:10.1149/1.2113792.
