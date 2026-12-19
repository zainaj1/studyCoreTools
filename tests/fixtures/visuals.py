"""One realistic spec per kind, plus the largest ones the limits allow."""

VISUALS = {
    "process_flow": {"kind": "process_flow", "steps": [
        {"label": "Light reactions", "sublabel": "thylakoid membrane", "role": "energy",
         "arrow": "ATP + NADPH"},
        {"label": "Calvin cycle", "sublabel": "stroma", "role": "output"}]},
    "process_flow_long": {"kind": "process_flow", "steps": [
        {"label": label, "role": role, "arrow": arrow} for label, role, arrow in (
            ("Request arrives", "input", "HTTP"), ("Load balancer", "main", "routes"),
            ("App server", "main", "query"), ("Database", "neutral", "rows"),
            ("Build the page", "main", "HTML"), ("Browser", "output", None))]},
    "process_flow_eight": {"kind": "process_flow", "steps": [
        {"label": f"Step number {n}", "sublabel": "with a detail line"} for n in range(1, 9)]},
    "cycle": {"kind": "cycle", "center": "Water cycle", "stages": [
        {"label": "Evaporation", "role": "energy"}, {"label": "Condensation", "role": "main"},
        {"label": "Precipitation", "role": "input"}, {"label": "Collection", "role": "input"}]},
    "cycle_three": {"kind": "cycle", "stages": [
        {"label": "Plan"}, {"label": "Do"}, {"label": "Review what happened"}]},
    "cycle_five": {"kind": "cycle", "center": "Event loop", "stages": [
        {"label": f"Stage {n} of the loop"} for n in range(1, 6)]},
    "cycle_krebs": {"kind": "cycle", "center": "Krebs cycle", "stages": [
        {"label": label} for label in ("Citrate", "Isocitrate", "α-Ketoglutarate",
        "Succinyl-CoA", "Succinate", "Fumarate", "Malate")]},
    "input_output": {"kind": "input_output", "inputs": ["light", "H_{2}O", "CO_{2}"],
        "process": "chloroplast", "outputs": ["glucose", "O_{2}"], "illustration": "leaf"},
    "input_output_plain": {"kind": "input_output", "inputs": ["source code"],
        "process": "Compiler front end and optimiser", "outputs": ["machine code", "warnings"]},
    "comparison": {"kind": "comparison", "left_title": "Mitosis", "right_title": "Meiosis",
        "left": ["One division", "Two identical diploid cells", "Growth and repair"],
        "right": ["Two divisions", "Four different haploid cells",
                  "Makes gametes, with crossing over in prophase I"],
        "shared": ["DNA is copied once before division"]},
    "hierarchy": {"kind": "hierarchy", "root": "Chemical bonds", "branches": [
        {"label": "Ionic", "children": ["Metal + non-metal", "Electrons transferred"]},
        {"label": "Covalent", "children": ["Polar", "Non-polar", "Electrons shared"]},
        {"label": "Metallic", "children": ["Sea of delocalised electrons"]}]},
    "timeline": {"kind": "timeline", "events": [
        {"date": "1789", "label": "The Estates-General meets; the Bastille falls in July"},
        {"date": "1791", "label": "First constitution limits the king"},
        {"date": "1793–94", "label": "The Terror: the Committee of Public Safety governs, "
         "and thousands are executed"},
        {"date": "1799", "label": "Napoleon takes power"}]},
    "labeled_structure": {"kind": "labeled_structure", "illustration": "neuron", "labels": [
        {"part": "dendrite", "text": "**Dendrites** receive signals"},
        {"part": "nucleus", "text": "Nucleus"},
        {"part": "axon", "text": "Axon carries the action potential away from the cell body"},
        {"part": "terminal", "text": "Terminals release neurotransmitter"}]},
    "venn_two": {"kind": "venn", "sets": [
        {"label": "Plant cell", "items": ["cell wall", "chloroplasts", "large vacuole"]},
        {"label": "Animal cell", "items": ["centrioles", "lysosomes"]}],
        "overlaps": [{"sets": [0, 1], "items": ["nucleus", "mitochondria", "ribosomes"]}]},
    "venn_three": {"kind": "venn", "sets": [
        {"label": "Arteries", "items": ["thick walls"]},
        {"label": "Veins", "items": ["valves"]},
        {"label": "Capillaries", "items": ["one cell thick"]}],
        "overlaps": [{"sets": [0, 1], "items": ["smooth muscle"]},
                     {"sets": [0, 1, 2], "items": ["carry blood", "endothelial lining"]}]},
    "bar_chart": {"kind": "bar_chart", "y_label": "Bond energy", "unit": "kJ/mol", "points": [
        {"label": "H–H", "value": 436}, {"label": "C–H", "value": 413},
        {"label": "O=O", "value": 495}, {"label": "N≡N", "value": 941}]},
    "bar_chart_negative": {"kind": "bar_chart", "y_label": "ΔH", "unit": "kJ/mol", "points": [
        {"label": "Burning CH_{4}", "value": -890}, {"label": "Melting ice", "value": 6.01},
        {"label": "Photosynthesis", "value": 2803}]},
    "line_chart": {"kind": "line_chart", "y_label": "Temperature", "unit": "°C",
        "x_label": "Time (min)", "points": [
        {"label": str(t), "value": v} for t, v in ((0, 20), (2, 35), (4, 61), (6, 88), (8, 100))]},
    "concept_map": {"kind": "concept_map", "nodes": [
        {"id": "demand", "label": "Demand", "role": "input"},
        {"id": "supply", "label": "Supply", "role": "input"},
        {"id": "price", "label": "Price", "role": "main"},
        {"id": "quantity", "label": "Quantity traded", "role": "output"},
        {"id": "income", "label": "Consumer income"}],
        "edges": [{"source": "income", "target": "demand", "label": "raises, for normal goods"},
                  {"source": "demand", "target": "price", "label": "pushes up"},
                  {"source": "supply", "target": "price", "label": "pushes down"},
                  {"source": "price", "target": "quantity", "label": "settles"}]},
    "concept_map_dense": {"kind": "concept_map", "nodes": [
        {"id": f"n{n}", "label": f"Idea number {n}"} for n in range(8)],
        "edges": [{"source": f"n{a}", "target": f"n{b}", "label": f"leads from {a} to {b}"}
                  for a, b in ((0, 1), (1, 2), (2, 3), (3, 4), (4, 5), (5, 6), (6, 7), (0, 4))]},
}  # fmt: skip
