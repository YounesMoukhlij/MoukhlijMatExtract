# The job files, by material

One job file of the web search per family of solid electrolytes, cathodes and anodes, ready in
`~/MoukhlijMatExtract/configs/` (folders `electrolyte/`, `cathode/` and `anode/`) once MME is installed and started;
they are yours to edit. Each has its own queries,
topic words, exclusions, DOI list, PDF folder and database (`WebScraping/web_output_<name>`). Three files search a
whole domain at once: `sse.yaml` (solid electrolytes), `cathode.yaml` and `anode.yaml`.

- [Solid electrolytes](#solid-electrolytes)
- [Cathodes](#cathodes)
- [Anodes](#anodes)

## Solid electrolytes

`garnet_nasicon.yaml` holds garnet and NASICON together.

The literature groups electrolytes in more than one way, and so do the files. **Kind** says which:
- **crystal-structure type** — one prototype structure and its relatives (garnet, NASICON, argyrodite, …);
- **chemical family** — by anion or polyanion, whatever the structure (halides, nitrides, fluorides, …);
- **composition system** — glasses and glass-ceramics along a join (Li2S–P2S5);
- **material class** — polymers, composites, amorphous films;
- **grouping by mobile ion** — the multivalent conductors.

A material can belong to more than one: Li6PS5Cl is an argyrodite (structure type) and a sulfide-halide
(mixed-anion chemical family). The files overlap where the literature does; each keeps its own database.

| Job file | Family | Kind | Prototype, space groups | Mobile ions | Examples | Queries | Topic words |
|---|---|---|---|---|---|---:|---:|
| [`garnet.yaml`](../resources/configs/electrolyte/garnet.yaml) | Garnet-type solid electrolytes | crystal-structure type | garnet A3B2(XO4)3; Li7La3Zr2O12: cubic Ia-3d, tetragonal I41/acd | lithium | Li7La3Zr2O12, Li6.4La3Zr1.4Ta0.6O12, Li6.5La3Zr1.5Ta0.5O12, Li6.25Al0.25La3Zr2O12, Li6.75La3Zr1.75Ta0.25O12 | 391 | 61 |
| [`nasicon.yaml`](../resources/configs/electrolyte/nasicon.yaml) | NASICON-type solid electrolytes | crystal-structure type | NZP / NaZr2(PO4)3 framework, rhombohedral R-3c; Na3Zr2Si2PO12 also monoclinic C2/c | lithium, sodium | Na3Zr2Si2PO12, Na1+xZr2SixP3-xO12, Na3.4Zr2Si2.4P0.6O12, Na3Sc2(PO4)3, Na3Hf2Si2PO12 | 426 | 68 |
| [`lisicon.yaml`](../resources/configs/electrolyte/lisicon.yaml) | LISICON and thio-LISICON solid electrolytes | crystal-structure type | gamma-Li3PO4 (Pnma): Li14Zn(GeO4)4; thio-LISICON Li4-xGe1-xPxS4 | lithium | gamma-Li3PO4, γ-Li3PO4, Li3PO4-type, Li14Zn(GeO4)4, Li4SiO4 | 180 | 47 |
| [`lgps.yaml`](../resources/configs/electrolyte/lgps.yaml) | LGPS-type (Li10GeP2S12 family) solid electrolytes | crystal-structure type | Li10GeP2S12, tetragonal P42/nmc | lithium | Li10GeP2S12-type, Li10GeP2S12, Li10SnP2S12, Li10SiP2S12, Li11Si2PS12 | 181 | 34 |
| [`argyrodite.yaml`](../resources/configs/electrolyte/argyrodite.yaml) | Argyrodite-type solid electrolytes | crystal-structure type | Ag8GeS6 argyrodite; Li6PS5X, cubic F-43m | lithium, sodium | Li6PS5Cl, Li6PS5Br, Li6PS5I, Li6PS5X, Li5.5PS4.5Cl1.5 | 213 | 38 |
| [`sulfide_glass.yaml`](../resources/configs/electrolyte/sulfide_glass.yaml) | Thiophosphate glasses, glass-ceramics and sodium thio-salts | composition system | Li2S-P2S5 and Na2S-P2S5 glasses and glass-ceramics; Li7P3S11 (P-1), beta-Li3PS4 (Pnma), cubic Na3PS4 (I-43m) | lithium, sodium | Li2S-P2S5, Li7P3S11, Li3PS4, β-Li3PS4, beta-Li3PS4 | 230 | 59 |
| [`perovskite.yaml`](../resources/configs/electrolyte/perovskite.yaml) | Perovskite-type lithium-ion conductors (LLTO and relatives) | crystal-structure type | ABO3 perovskite, A-site deficient; Li3xLa2/3-xTiO3 (P4/mmm, Cmmm) | lithium | Li3xLa2/3-xTiO3, La2/3-xLi3xTiO3, Li0.33La0.56TiO3, Li0.34La0.51TiO2.94, Li0.5La0.5TiO3 | 178 | 32 |
| [`antiperovskite.yaml`](../resources/configs/electrolyte/antiperovskite.yaml) | Anti-perovskite solid electrolytes | crystal-structure type | anti-perovskite (anti-ABX3); Li3OCl, cubic Pm-3m | lithium, sodium | Li3OCl, Li3OBr, Li3OCl0.5Br0.5, Li3OI, Li2OHCl | 219 | 43 |
| [`halide.yaml`](../resources/configs/electrolyte/halide.yaml) | Halide and oxyhalide solid electrolytes | chemical family (anion: Cl, Br, I, F; oxyhalides) | Li3MX6 (Li3YCl6 P-3m1, Li3InCl6 C2/m), Li2MCl6 (Li2ZrCl6 P-3m1) | lithium, sodium | Li3MCl6, Li3MX6, Li2MCl6, Na3MCl6, Li3YCl6 | 285 | 86 |
| [`complex_hydride.yaml`](../resources/configs/electrolyte/complex_hydride.yaml) | Complex hydride and closo-borate solid electrolytes | chemical family (complex anions BH4-, closo-borates) | LiBH4 (high-T P63mc), Li2B12H12, LiCB11H12 | lithium, sodium, magnesium | LiBH4, LiBH4-LiI, Li4(BH4)3I, LiBH4-LiNH2, Li2(BH4)(NH2) | 272 | 54 |
| [`beta_alumina.yaml`](../resources/configs/electrolyte/beta_alumina.yaml) | Beta-alumina solid electrolytes | crystal-structure type | beta-alumina P63/mmc, beta''-alumina R-3m | sodium, potassium | Na-β''-Al2O3, Na-β-Al2O3, NaAl11O17, Na1.67Mg0.67Al10.33O17, Na2O·5.33Al2O3 | 160 | 25 |
| [`lipon.yaml`](../resources/configs/electrolyte/lipon.yaml) | LiPON and oxide-glass thin-film electrolytes | material class (amorphous thin films and oxide glasses) | amorphous Li-P-O-N; lithium borate and borophosphate glasses | lithium | Li3.3PO3.9N0.17, Li2.9PO3.3N0.46, Li3PO4, Li3BO3, Li2O-B2O3 | 173 | 34 |
| [`nitride.yaml`](../resources/configs/electrolyte/nitride.yaml) | Nitride, amide and imide solid electrolytes | chemical family (anion: N3-, with amides and imides) | Li3N (P6/mmm); nitridophosphates (Li7PN4), nitridosilicates (Li2SiN2) | lithium | Li3N, α-Li3N, β-Li3N, Li7PN4, LiPN2 | 188 | 44 |
| [`fluoride.yaml`](../resources/configs/electrolyte/fluoride.yaml) | Fluoride, oxyfluoride and fluoride-ion solid electrolytes | chemical family (anion: F-, with oxyfluorides) | tysonite LaF3 (P-3c1), fluorite (Fm-3m); Li3AlF6 | lithium, sodium, fluoride | LaF3, La1-xBaxF3-x, La0.9Ba0.1F2.9, CeF3, BaF2 | 231 | 48 |
| [`mixed_anion.yaml`](../resources/configs/electrolyte/mixed_anion.yaml) | Mixed-anion solid electrolytes (oxysulfides, sulfide-halides, nitride-halides) | chemical family (two or more anions) | oxysulfides, sulfide-halides (Li7P2S8I), nitride-halides (Li6NBr3) | lithium, sodium | Li7P2S8I, Li4PS4I, Li3PS4-xOx, Li2S-P2S5-P2O5, Li2S-P2S5-Li3PO4 | 176 | 41 |
| [`oxide_chemistry.yaml`](../resources/configs/electrolyte/oxide_chemistry.yaml) | Oxide conductors by chemistry: niobates, tantalates, zirconates, aluminates, borates, silicates, … | chemical families (oxide anions) | niobates, tantalates, zirconates, aluminates, titanates, tungstates, molybdates, borates, silicates, germanates | lithium, sodium | LiNbO3, Li3NbO4, Li7NbO6, LiTaO3, Li3TaO4 | 268 | 59 |
| [`oxide_structure.yaml`](../resources/configs/electrolyte/oxide_structure.yaml) | Oxide conductors by structure type: spinel, pyrochlore, scheelite, brownmillerite, olivine-related | crystal-structure types not covered elsewhere | spinel (Fd-3m), pyrochlore (Fd-3m), scheelite (I41/a), brownmillerite, olivine-related, layered | lithium, sodium | — | 185 | 34 |
| [`polymer.yaml`](../resources/configs/electrolyte/polymer.yaml) | Polymer electrolytes (solvent-free, gel, single-ion, block copolymer) | material class (polymer electrolytes) | polyethers (PEO), polycarbonates, polysiloxanes, PVDF-HFP and PAN gels, single-ion polymers, block copolymers | lithium, sodium | — | 247 | 32 |
| [`hybrid.yaml`](../resources/configs/electrolyte/hybrid.yaml) | Composite and framework electrolytes (polymer-ceramic, MOF, COF, plastic crystals, ionogels) | material class (composites and framework electrolytes) | polymer-ceramic composites, MOF and COF electrolytes, plastic crystals, ionogels | lithium, sodium | — | 250 | 24 |
| [`multivalent.yaml`](../resources/configs/electrolyte/multivalent.yaml) | Multivalent-ion solid electrolytes (Mg2+, Ca2+, Zn2+, Al3+, Sc3+) | grouping by mobile ion (Mg2+, Ca2+, Zn2+, Al3+, Sc3+) | spinel MgSc2Se4, NASICON-type MgZr4(PO4)6, Sc2(WO4)3 type, Mg(BH4)2 | magnesium, calcium, zinc | MgSc2Se4, MgSc2S4, MgZr4(PO4)6, Mg0.5Zr2(PO4)3, Mg0.5Ti2(PO4)3 | 277 | 50 |

Every family's queries add, to its own: each of its main names with every transport measurement and method
(ionic conductivity, activation energy, migration barrier, NMR, AIMD, …), the older names of fast ion conduction
(fast ion conductor, superionic conductor) and the transport mechanisms (concerted migration, vacancy and
interstitial mechanisms, paddle-wheel, percolation, bottleneck size), and a longer list of single compositions, each
with its ionic conductivity and activation energy. A formula is found however a title writes
it (spaces, subscripts), and a part of a family's formula finds its doped members.

## Cathodes

| Job file | Materials | Structure | Examples | Queries | Topic words |
|---|---|---|---|---:|---:|
| [`cathode_lco.yaml`](../resources/configs/cathode/cathode_lco.yaml) | Lithium cobalt oxide cathodes (LiCoO2) | layered, R-3m (O3) | LiCoO2, Li0.5CoO2 | 101 | 15 |
| [`cathode_nmc_nca.yaml`](../resources/configs/cathode/cathode_nmc_nca.yaml) | Nickel-based layered cathodes (NMC, NCA, LiNiO2) | layered, R-3m (O3) | LiNi0.8Mn0.1Co0.1O2, LiNi0.8Co0.15Al0.05O2, LiNiO2 | 149 | 40 |
| [`cathode_lithium_rich.yaml`](../resources/configs/cathode/cathode_lithium_rich.yaml) | Lithium-rich layered cathodes | layered, C2/m and R-3m | Li2MnO3, Li1.2Ni0.13Mn0.54Co0.13O2, Li2RuO3 | 109 | 30 |
| [`cathode_spinel.yaml`](../resources/configs/cathode/cathode_spinel.yaml) | Spinel cathodes (LiMn2O4, LiNi0.5Mn1.5O4) | spinel, Fd-3m (ordered LNMO P4332) | LiMn2O4, LiNi0.5Mn1.5O4 | 100 | 23 |
| [`cathode_olivine.yaml`](../resources/configs/cathode/cathode_olivine.yaml) | Olivine phosphate cathodes (LiFePO4, LiMnPO4, LMFP) | olivine, Pnma | LiFePO4, LiMnPO4, LiCoPO4 | 137 | 31 |
| [`cathode_polyanion.yaml`](../resources/configs/cathode/cathode_polyanion.yaml) | Polyanion cathodes other than olivines (NASICON phosphates, fluorophosphates, silicates, sulfates, borates) | NASICON (R-3c), monoclinic (P21/n), tavorite, alluaudite | Na3V2(PO4)3, Li3V2(PO4)3, Na3V2(PO4)2F3 | 165 | 56 |
| [`cathode_disordered_rocksalt.yaml`](../resources/configs/cathode/cathode_disordered_rocksalt.yaml) | Cation-disordered rock-salt cathodes (DRX) | disordered rock-salt, Fm-3m | Li1.2Mn0.4Ti0.4O2, Li1.3Mn0.4Nb0.3O2, Li2MnO2F | 111 | 34 |
| [`cathode_sulfur.yaml`](../resources/configs/cathode/cathode_sulfur.yaml) | Sulfur, selenium and lithium sulfide cathodes | molecular S8 (Fddd); Li2S anti-fluorite, Fm-3m | S8, Li2S, SeS2 | 153 | 22 |
| [`cathode_conversion.yaml`](../resources/configs/cathode/cathode_conversion.yaml) | Conversion cathodes (metal fluorides, chlorides, sulfides) | FeF3 (R-3c), rutile FeF2, pyrite FeS2 | FeF3, FeF2, FeS2, TiS2 | 159 | 32 |
| [`cathode_sodium_layered.yaml`](../resources/configs/cathode/cathode_sodium_layered.yaml) | Layered sodium and potassium oxide cathodes | layered P2 (P63/mmc), O3 (R-3m); tunnel (Pbam) | NaxCoO2, Na2/3Ni1/3Mn2/3O2, NaCrO2 | 157 | 46 |
| [`cathode_prussian_blue.yaml`](../resources/configs/cathode/cathode_prussian_blue.yaml) | Prussian blue analogue cathodes | open framework, Fm-3m; monoclinic and rhombohedral forms | Na2Fe[Fe(CN)6], K2Mn[Fe(CN)6] | 133 | 30 |
| [`cathode_multivalent.yaml`](../resources/configs/cathode/cathode_multivalent.yaml) | Cathodes for zinc, magnesium, calcium and aluminium batteries | alpha-, delta-MnO2; layered V2O5 (Pmmn); Chevrel Mo6S8 (R-3) | MnO2, V2O5, Mo6S8, MgMn2O4 | 203 | 43 |

## Anodes

| Job file | Materials | Structure | Examples | Queries | Topic words |
|---|---|---|---|---:|---:|
| [`anode_graphite.yaml`](../resources/configs/anode/anode_graphite.yaml) | Graphite and graphitic carbon anodes | graphite, P63/mmc; LiC6, P6/mmm | LiC6, LiC12, KC8 | 120 | 17 |
| [`anode_hard_carbon.yaml`](../resources/configs/anode/anode_hard_carbon.yaml) | Hard and soft carbon anodes | disordered (non-graphitic) carbon | — | 122 | 17 |
| [`anode_silicon.yaml`](../resources/configs/anode/anode_silicon.yaml) | Silicon and silicon-based anodes | diamond, Fd-3m; Li15Si4, I-43d | Si, SiOx, Li15Si4 | 161 | 26 |
| [`anode_alloy.yaml`](../resources/configs/anode/anode_alloy.yaml) | Alloy anodes other than silicon (Sn, Sb, Ge, P, Bi, In, Al, Mg) | Sn (I41/amd), Sb (R-3m), black P (Cmce), Li-In | Li22Sn5, Li3Sb, Na3P, LiIn | 260 | 33 |
| [`anode_titanate.yaml`](../resources/configs/anode/anode_titanate.yaml) | Titanium oxide and titanate anodes | spinel Li4Ti5O12 (Fd-3m); anatase TiO2 (I41/amd) | Li4Ti5O12, TiO2, Na2Ti3O7 | 172 | 45 |
| [`anode_niobium_oxide.yaml`](../resources/configs/anode/anode_niobium_oxide.yaml) | Niobium oxide and Wadsley-Roth anodes | Wadsley-Roth (crystallographic shear) and bronze structures | Nb2O5, TiNb2O7, Nb16W5O55 | 193 | 48 |
| [`anode_conversion.yaml`](../resources/configs/anode/anode_conversion.yaml) | Conversion anodes (transition-metal oxides, sulfides, selenides, phosphides) | corundum Fe2O3, spinel Co3O4, rutile SnO2, layered MoS2 | Fe2O3, Co3O4, SnO2, MoS2 | 259 | 24 |
| [`anode_mxene_2d.yaml`](../resources/configs/anode/anode_mxene_2d.yaml) | MXene and other two-dimensional anodes | two-dimensional layers | Ti3C2, V2C, Mo2C | 287 | 24 |
| [`anode_lithium_metal.yaml`](../resources/configs/anode/anode_lithium_metal.yaml) | Lithium metal anodes and their interphases | body-centred cubic, Im-3m | Li | 121 | 18 |
| [`anode_sodium_potassium_metal.yaml`](../resources/configs/anode/anode_sodium_potassium_metal.yaml) | Sodium and potassium metal anodes | body-centred cubic, Im-3m | Na, K, NaK | 136 | 21 |
| [`anode_zinc_magnesium_metal.yaml`](../resources/configs/anode/anode_zinc_magnesium_metal.yaml) | Zinc, magnesium, calcium and aluminium metal anodes | hexagonal Zn and Mg (P63/mmc); cubic Ca and Al (Fm-3m) | Zn, Mg, Ca, Al | 173 | 24 |

The queries of an electrode job ask for its main names with the diffusion coefficient, the activation energy, the
migration barrier, the conductivities and the methods that give them (GITT, impedance, NMR, first principles,
molecular dynamics), and for each single compound of a longer list its ion diffusion and its activation energy. For metal anodes they ask for self- and surface diffusion, the interphase and the charge transfer.
The files overlap where the literature does (NaTi2(PO4)3 is a NASICON-type anode); each keeps its own database.
