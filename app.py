# app.py — Smart Load Balancer (Streamlit demo)
import streamlit as st
import plotly.graph_objects as go
import time

# --- Simple power allocator (weighted water-fill style) ---
def allocate_power(total_power, vehicles):
    remaining = total_power
    allocations = {v["name"]: 0.0 for v in vehicles}
    active = [v for v in vehicles if v["soc"] < 100 and v.get("charging", True)]
    for v in active:
        v["_weight"] = v["weight"] * max(0.01, (100.0 - v["soc"]))
    while active and remaining > 1e-6:
        wsum = sum(v["_weight"] for v in active)
        candidates = {v["name"]: remaining * (v["_weight"]/wsum) for v in active}
        saturated = []
        for v in active:
            c = candidates[v["name"]]
            if c >= v["p_max"]:
                allocations[v["name"]] = v["p_max"]
                remaining -= v["p_max"]
                saturated.append(v)
            else:
                allocations[v["name"]] = c
        if not saturated:
            break
        active = [v for v in active if v not in saturated]
    return allocations

# --- Streamlit UI ---
st.set_page_config(page_title="Smart EV Load Balancer", layout="wide")
st.title("⚡ Smart Load Balancing — Multi-EV Wireless Charging (Demo)")

# Initialize defaults
if "vehicles" not in st.session_state:
    st.session_state.vehicles = [
        {"name":"Car A", "soc":30.0, "p_max":22.0, "tier":"Premium", "weight":1.5, "capacity_kwh":60.0, "charging":True},
        {"name":"Car B", "soc":45.0, "p_max":11.0, "tier":"Standard","weight":1.0, "capacity_kwh":50.0, "charging":True},
        {"name":"Car C", "soc":60.0, "p_max":7.0,  "tier":"Standard","weight":1.0, "capacity_kwh":40.0, "charging":True},
    ]
if "log" not in st.session_state:
    st.session_state.log = []

# Sidebar controls
st.sidebar.header("Controls")
P_total = st.sidebar.slider("Grid Power (kW)", 5, 200, 50, step=1)
tick_s = st.sidebar.slider("Tick interval (s)", 0.2, 2.0, 0.8, step=0.2)
sim_speed = st.sidebar.slider("Sim speed (x)", 1, 300, 60)

# Configure vehicles
num = st.sidebar.slider("Number of vehicles", 1, 6, len(st.session_state.vehicles))
for i in range(num):
    if i >= len(st.session_state.vehicles):
        st.session_state.vehicles.append({"name":f"Car {i+1}", "soc":30.0, "p_max":10.0, "tier":"Standard", "weight":1.0, "capacity_kwh":50.0, "charging":True})
    v = st.session_state.vehicles[i]
    st.sidebar.markdown(f"### {v['name']}")
    v["soc"] = st.sidebar.slider(f"SOC {v['name']} (%)", 0.0, 100.0, float(v["soc"]), step=1.0, key=f"soc_{i}")
    v["p_max"] = st.sidebar.slider(f"Max Power {v['name']} (kW)", 1.0, 60.0, float(v["p_max"]), step=1.0, key=f"pmax_{i}")
    v["tier"] = st.sidebar.selectbox(f"Tier {v['name']}", ["Premium","Standard"], index=0 if v.get("tier","Standard")=="Premium" else 1, key=f"tier_{i}")
    v["weight"] = 1.5 if v["tier"]=="Premium" else 1.0
    v["capacity_kwh"] = st.sidebar.number_input(f"Battery kWh {v['name']}", 10.0, 200.0, float(v.get("capacity_kwh",50.0)), step=1.0, key=f"cap_{i}")
    v["charging"] = st.sidebar.checkbox(f"Enable charging {v['name']}", value=v.get("charging", True), key=f"enable_{i}")

st.session_state.vehicles = st.session_state.vehicles[:num]

# Controls: start/stop/reset
col1, col2, col3 = st.columns([1,1,1])
if col1.button("▶ Start"):
    st.session_state.running = True
if col2.button("■ Stop"):
    st.session_state.running = False
if col3.button("↺ Reset log"):
    st.session_state.log = []

if "running" not in st.session_state:
    st.session_state.running = False

# Display area
left, right = st.columns([2,1])
with left:
    plot_area = st.empty()
    table_area = st.empty()
with right:
    st.subheader("Status")
    status_area = st.empty()
    st.subheader("Event Log")
    log_area = st.empty()

# Previous allocations (for change detection)
if "prev_alloc" not in st.session_state:
    st.session_state.prev_alloc = {v["name"]: 0.0 for v in st.session_state.vehicles}

def step():
    vehicles = st.session_state.vehicles
    allocations = allocate_power(P_total, vehicles)
    efficiency = 0.92
    for v in vehicles:
        p = allocations.get(v["name"], 0.0) * efficiency
        dt_h = (tick_s * sim_speed) / 3600.0
        delta_pct = (p * dt_h / max(1.0, v["capacity_kwh"])) * 100.0
        old = v["soc"]
        v["soc"] = min(100.0, v["soc"] + delta_pct)
        if old < 100.0 and v["soc"] >= 100.0:
            st.session_state.log.append(f"✅ {v['name']} reached 100% → freed {allocations.get(v['name'],0.0):.1f} kW")
            v["charging"] = False
            allocations[v["name"]] = 0.0

    # Plot SOC bars
    bars = []
    for v in vehicles:
        color = "#FFD700" if v["tier"]=="Premium" else "#8ECDF7"
        bars.append(go.Bar(name=v["name"], x=[v["soc"]], y=[v["name"]], orientation='h', marker_color=color, hovertext=f"{allocations.get(v['name'],0.0):.2f} kW"))
    fig = go.Figure(data=bars)
    fig.update_layout(title="Battery State of Charge (%)", xaxis=dict(range=[0,100]), height=420, barmode='stack', showlegend=False)
    fig.update_xaxes(title="SOC (%)")
    fig.update_yaxes(autorange="reversed")

    plot_area.plotly_chart(fig, use_container_width=True)

    # Table of allocations
    rows = []
    for v in vehicles:
        rows.append({"Vehicle": v["name"], "Tier": v["tier"], "SOC (%)": f"{v['soc']:.1f}", "Allocated kW": f"{allocations.get(v['name'],0.0):.2f}", "Max kW": f"{v['p_max']:.1f}"})
    table_area.table(rows)

    # Status text and log diff
    status_text = ""
    for v in vehicles:
        prev = st.session_state.prev_alloc.get(v["name"], 0.0)
        cur = allocations.get(v["name"], 0.0)
        if abs(cur - prev) > 0.5:
            st.session_state.log.append(f"↺ Allocation change: {v['name']} {prev:.1f} → {cur:.1f} kW")
        status_text += f"**{v['name']}** — SOC: {v['soc']:.1f}% | Alloc: {cur:.1f} kW | Tier: {v['tier']}  \n"
        st.session_state.prev_alloc[v["name"]] = cur
    status_area.markdown(status_text)

    st.session_state.log = st.session_state.log[-80:]
    log_area.text_area("System Event Log", value="\n".join(st.session_state.log), height=300)

# Run or show one snapshot
if st.session_state.running:
    try:
        while st.session_state.running:
            step()
            time.sleep(tick_s)
    except Exception:
        st.session_state.running = False
else:
    step()
