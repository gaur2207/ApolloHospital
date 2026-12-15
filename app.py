from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

st.set_page_config(page_title="Apollo Appointments Dashboard", page_icon="🏥", layout="wide")

DATA = Path(__file__).parent / "data"
TEAL, RED, AMBER, BLUE, GREY = "#13A89E", "#E4572E", "#F2A541", "#1F77B4", "#8D99AE"
STATUS_COLORS = {"Completed": TEAL, "No-Show": RED, "Cancelled": AMBER, "Scheduled": GREY}


# ---------------------------------------------------------------- data
@st.cache_data
def load_data():
    fact = pd.read_csv(
        DATA / "apollo_appointments_fact.csv",
        keep_default_na=False,
        na_values=["", "NaN"],
        parse_dates=["appointment_date", "booking_date"],
    )
    doctors = pd.read_csv(DATA / "apollo_doctors_dim.csv", keep_default_na=False, na_values=["", "NaN"])
    fact = fact.merge(
        doctors[["doctor_id", "doctor_name", "experience_years", "rating", "total_reviews"]],
        on="doctor_id",
        how="left",
    )
    fact["month"] = fact["appointment_date"].dt.to_period("M").dt.to_timestamp()
    fact["lead_group"] = pd.cut(
        fact["booking_lead_days"],
        bins=[-1, 0, 3, 7, 14, 30, 10_000],
        labels=["Same day", "1-3 days", "4-7 days", "8-14 days", "15-30 days", "30+ days"],
    )
    fact["day_type"] = fact["appointment_day_of_week"].apply(lambda d: "Weekend" if d >= 5 else "Weekday")
    fact["prior_noshows"] = fact["patient_prior_no_shows"].clip(upper=3).astype(str).replace("3", "3+")
    return fact, doctors


fact, doctors = load_data()

AGE_ORDER = ["Child (0-12)", "Teen (13-18)", "Young Adult (19-30)", "Adult (31-45)", "Middle-aged (46-60)", "Senior (60+)"]
REMINDER_ORDER = ["No Reminder", "SMS Only", "SMS + WhatsApp", "SMS + WhatsApp + Call"]
TOD_ORDER = ["Morning", "Afternoon", "Evening"]


# ---------------------------------------------------------------- sidebar filters
st.sidebar.title("🏥 Filters")
years = st.sidebar.multiselect("Year", sorted(fact["appointment_year"].unique()), default=sorted(fact["appointment_year"].unique()))
cities = st.sidebar.multiselect("City", sorted(fact["city"].unique()))
specs = st.sidebar.multiselect("Specialty", sorted(fact["specialty"].unique()))
types = st.sidebar.multiselect("Appointment Type", sorted(fact["appointment_type"].unique()))
st.sidebar.caption("Khali chhodne par 'All' maana jayega.")

df = fact[fact["appointment_year"].isin(years)] if years else fact
if cities:
    df = df[df["city"].isin(cities)]
if specs:
    df = df[df["specialty"].isin(specs)]
if types:
    df = df[df["appointment_type"].isin(types)]

if df.empty:
    st.warning("Is filter combination me koi data nahi hai. Filters badlo.")
    st.stop()

completed = df[df["appointment_status"] == "Completed"]
base = df[df["appointment_status"].isin(["Completed", "No-Show", "Cancelled"])]  # Scheduled hata diye


def noshow_rate(frame, col):
    """Kisi bhi column ke har group ka No-Show Rate (%)."""
    out = frame.groupby(col, observed=True)["no_show_flag"].mean() * 100
    return out.reset_index(name="No-Show %")


def bar(data, x, y, title, color=BLUE, horizontal=False, fmt=".1f", sort=True, order=None):
    d = data.copy()
    if sort and order is None:
        d = d.sort_values(y if not horizontal else y, ascending=horizontal)
    fig = px.bar(d, x=y if horizontal else x, y=x if horizontal else y, orientation="h" if horizontal else "v",
                 title=title, text=y, color_discrete_sequence=[color])
    fig.update_traces(texttemplate="%{text:" + fmt + "}", textposition="outside", cliponaxis=False)
    if order:
        fig.update_xaxes(categoryorder="array", categoryarray=order) if not horizontal else fig.update_yaxes(categoryorder="array", categoryarray=order)
    fig.update_layout(xaxis_title=None, yaxis_title=None, margin=dict(t=50, b=10), height=380)
    return fig


def rs(v):
    return f"₹{v / 1e7:.2f} Cr" if v >= 1e7 else f"₹{v / 1e5:.2f} L"


# ---------------------------------------------------------------- header
st.title("Apollo Appointments Dashboard")
st.caption(f"{len(df):,} appointments • {df['appointment_date'].min():%d %b %Y} – {df['appointment_date'].max():%d %b %Y}")

tabs = st.tabs(["📊 Business Overview", "🚫 No-Show Analysis", "🔔 Reminders & Engagement",
                "👥 Patient Segments", "💰 Financial", "🩺 Doctors & Quality"])

# ================================================================ 1. OVERVIEW
with tabs[0]:
    noshow_pct = base["no_show_flag"].mean() * 100
    lost = df.loc[df["appointment_status"] == "No-Show", "consultation_fee"].sum()
    earned = completed["revenue_realized"].sum()
    c = st.columns(6)
    c[0].metric("Total Appointments", f"{len(df):,}")
    c[1].metric("Completed", f"{len(completed):,}")
    c[2].metric("No-Show Rate", f"{noshow_pct:.1f}%")
    c[3].metric("Revenue Realized", rs(earned))
    c[4].metric("Revenue Lost (No-Show)", rs(lost))
    c[5].metric("Avg Satisfaction", f"{completed['patient_satisfaction_score'].mean():.2f} / 5")

    monthly = df.groupby("month").size().reset_index(name="Appointments")
    fig = px.line(monthly, x="month", y="Appointments", markers=True, title="Monthly Appointments", color_discrete_sequence=[BLUE])
    fig.update_layout(xaxis_title=None, height=380, margin=dict(t=50, b=10))
    st.plotly_chart(fig, width="stretch")

    a, b = st.columns(2)
    status = df["appointment_status"].value_counts().reset_index()
    status.columns = ["Status", "Count"]
    fig = px.pie(status, names="Status", values="Count", hole=0.45, title="Appointment Outcomes",
                 color="Status", color_discrete_map=STATUS_COLORS)
    a.plotly_chart(fig, width="stretch")

    channel = df["booking_channel"].value_counts().reset_index()
    channel.columns = ["Channel", "Appointments"]
    b.plotly_chart(bar(channel, "Channel", "Appointments", "Appointments by Booking Channel", fmt=",.0f"), width="stretch")

    q = df.groupby(["appointment_year", "appointment_quarter"]).size().reset_index(name="Appointments")
    q["appointment_year"] = q["appointment_year"].astype(str)
    fig = px.bar(q, x="appointment_year", y="Appointments", color="appointment_quarter", barmode="group",
                 title="Quarterly Appointments by Year")
    fig.update_layout(xaxis_title=None, height=380, margin=dict(t=50, b=10))
    st.plotly_chart(fig, width="stretch")

# ================================================================ 2. NO-SHOW
with tabs[1]:
    st.subheader("Kahan aur kab no-show zyada hota hai?")
    st.caption("No-Show Rate = No-Show / (Completed + No-Show + Cancelled). Scheduled appointments shamil nahi.")
    a, b = st.columns(2)
    a.plotly_chart(bar(noshow_rate(base, "specialty"), "specialty", "No-Show %", "By Specialty", RED, horizontal=True), width="stretch")
    b.plotly_chart(bar(noshow_rate(base, "city"), "city", "No-Show %", "By City", AMBER, horizontal=True), width="stretch")

    a, b, c3 = st.columns(3)
    lead_order = ["Same day", "1-3 days", "4-7 days", "8-14 days", "15-30 days", "30+ days"]
    a.plotly_chart(bar(noshow_rate(base, "lead_group"), "lead_group", "No-Show %", "By Booking Lead Time", RED, order=lead_order), width="stretch")
    b.plotly_chart(bar(noshow_rate(base, "time_of_day"), "time_of_day", "No-Show %", "By Time of Day", TEAL, order=TOD_ORDER), width="stretch")
    c3.plotly_chart(bar(noshow_rate(base, "day_type"), "day_type", "No-Show %", "Weekday vs Weekend", AMBER, order=["Weekday", "Weekend"]), width="stretch")

    a, b = st.columns(2)
    a.plotly_chart(bar(noshow_rate(base, "appointment_type"), "appointment_type", "No-Show %", "By Appointment Type", RED), width="stretch")
    b.plotly_chart(bar(noshow_rate(base, "booking_channel"), "booking_channel", "No-Show %", "By Booking Channel", AMBER), width="stretch")

    heat = base.pivot_table(index="specialty", columns="time_of_day", values="no_show_flag", aggfunc="mean") * 100
    heat = heat[[c for c in TOD_ORDER if c in heat.columns]]
    fig = px.imshow(heat.round(1), text_auto=".1f", color_continuous_scale="YlOrRd", aspect="auto",
                    title="No-Show % : Specialty × Time of Day")
    fig.update_layout(height=480, xaxis_title=None, yaxis_title=None)
    st.plotly_chart(fig, width="stretch")

    cr = df[df["appointment_status"] == "Cancelled"]["cancellation_reason"].value_counts().reset_index()
    cr.columns = ["Reason", "Cancellations"]
    st.plotly_chart(bar(cr, "Reason", "Cancellations", "Cancellation Reasons", AMBER, horizontal=True, fmt=",.0f"), width="stretch")

# ================================================================ 3. REMINDERS
with tabs[2]:
    st.subheader("Kya reminders no-show kam karte hain?")
    rem = noshow_rate(base, "reminder_type").set_index("reminder_type").reindex(REMINDER_ORDER).reset_index()
    a, b = st.columns(2)
    a.plotly_chart(bar(rem, "reminder_type", "No-Show %", "No-Show Rate by Reminder Type", TEAL, order=REMINDER_ORDER), width="stretch")
    if rem["No-Show %"].notna().all():
        drop = rem["No-Show %"].iloc[0] - rem["No-Show %"].iloc[-1]
        b.metric("No Reminder → SMS+WhatsApp+Call", f"{drop:.1f} pp kam no-show")
    rs_ = noshow_rate(base, "reminders_sent")
    b.plotly_chart(bar(rs_.assign(reminders_sent=rs_["reminders_sent"].astype(str)), "reminders_sent", "No-Show %",
                       "No-Show Rate by Number of Reminders Sent", RED, sort=False), width="stretch")

    mix = pd.crosstab(base["booking_channel"], base["reminder_type"], normalize="index").mul(100).round(1)
    mix = mix[[c for c in REMINDER_ORDER if c in mix.columns]]
    fig = px.imshow(mix, text_auto=".1f", color_continuous_scale="Teal", aspect="auto",
                    title="Reminder Mix (%) by Booking Channel")
    fig.update_layout(height=380, xaxis_title=None, yaxis_title=None)
    st.plotly_chart(fig, width="stretch")

    mem = noshow_rate(base, "apollo_member")
    a, b = st.columns(2)
    a.plotly_chart(bar(mem, "apollo_member", "No-Show %", "Apollo Member vs Non-Member", TEAL), width="stretch")
    b.plotly_chart(bar(noshow_rate(base, "repeat_visit"), "repeat_visit", "No-Show %", "Repeat vs First-Time Patient", AMBER), width="stretch")

# ================================================================ 4. PATIENTS
with tabs[3]:
    st.subheader("Patient & Demographic Segmentation")
    a, b = st.columns(2)
    a.plotly_chart(bar(noshow_rate(base, "age_group"), "age_group", "No-Show %", "By Age Group", BLUE, order=AGE_ORDER), width="stretch")
    b.plotly_chart(bar(noshow_rate(base, "patient_gender"), "patient_gender", "No-Show %", "By Gender", TEAL), width="stretch")

    a, b = st.columns(2)
    a.plotly_chart(bar(noshow_rate(base, "prior_noshows"), "prior_noshows", "No-Show %", "By Prior No-Shows", RED, sort=False), width="stretch")
    chron = noshow_rate(base.assign(patient_chronic_condition=base["patient_chronic_condition"].fillna("None")), "patient_chronic_condition")
    b.plotly_chart(bar(chron, "patient_chronic_condition", "No-Show %", "By Chronic Condition", AMBER, horizontal=True), width="stretch")

    a, b = st.columns(2)
    vr = df["visit_reason"].value_counts().reset_index()
    vr.columns = ["Visit Reason", "Appointments"]
    a.plotly_chart(bar(vr, "Visit Reason", "Appointments", "Most Common Visit Reasons", BLUE, horizontal=True, fmt=",.0f"), width="stretch")
    b.plotly_chart(bar(noshow_rate(base, "visit_reason"), "visit_reason", "No-Show %", "No-Show Rate by Visit Reason", RED, horizontal=True), width="stretch")

    a, b = st.columns(2)
    tier = noshow_rate(base, "patient_city_tier")
    tier["patient_city_tier"] = "Tier " + tier["patient_city_tier"].astype(str)
    a.plotly_chart(bar(tier, "patient_city_tier", "No-Show %", "By Patient City Tier", AMBER, sort=False), width="stretch")
    ms = df["membership_type"].fillna("None").value_counts().reset_index()
    ms.columns = ["Membership", "Appointments"]
    fig = px.pie(ms, names="Membership", values="Appointments", hole=0.45, title="Membership Mix")
    b.plotly_chart(fig, width="stretch")

# ================================================================ 5. FINANCIAL
with tabs[4]:
    st.subheader("Financial Performance")
    potential = earned + lost
    c = st.columns(4)
    c[0].metric("Revenue Realized", rs(earned))
    c[1].metric("Lost to No-Shows", rs(lost), f"{lost / potential * 100:.1f}% of potential" if potential else None, delta_color="off")
    c[2].metric("Avg Revenue / Visit", f"₹{completed['revenue_realized'].mean():,.0f}")
    c[3].metric("Pending Payments", f"{(completed['payment_mode'] == 'Pending').mean() * 100:.1f}%")

    a, b = st.columns(2)
    lost_spec = (df[df["appointment_status"] == "No-Show"].groupby("specialty")["consultation_fee"].sum() / 1e6).reset_index(name="Rs Million")
    a.plotly_chart(bar(lost_spec, "specialty", "Rs Million", "Revenue Lost to No-Shows (₹ Million)", RED, horizontal=True, fmt=".2f"), width="stretch")
    avg_spec = completed.groupby("specialty")["revenue_realized"].mean().reset_index(name="Avg Revenue")
    b.plotly_chart(bar(avg_spec, "specialty", "Avg Revenue", "Avg Revenue per Visit by Specialty (₹)", BLUE, horizontal=True, fmt=",.0f"), width="stretch")

    a, b = st.columns(2)
    avg_type = completed.groupby("appointment_type")["revenue_realized"].mean().reset_index(name="Avg Revenue")
    a.plotly_chart(bar(avg_type, "appointment_type", "Avg Revenue", "Avg Revenue by Appointment Type (₹)", TEAL, fmt=",.0f"), width="stretch")
    city_rev = (completed.groupby("city")["revenue_realized"].sum() / 1e6).reset_index(name="Rs Million")
    b.plotly_chart(bar(city_rev, "city", "Rs Million", "Revenue by City (₹ Million)", BLUE, horizontal=True), width="stretch")

    mrev = (completed.groupby("month")["revenue_realized"].sum() / 1e6).reset_index(name="Rs Million")
    fig = px.line(mrev, x="month", y="Rs Million", markers=True, title="Monthly Revenue (₹ Million)", color_discrete_sequence=[TEAL])
    fig.update_layout(xaxis_title=None, height=360, margin=dict(t=50, b=10))
    st.plotly_chart(fig, width="stretch")

    a, b = st.columns(2)
    pay = pd.crosstab(completed["city"], completed["payment_mode"], normalize="index").mul(100)
    fig = px.bar(pay.reset_index().melt(id_vars="city", var_name="Payment Mode", value_name="%"),
                 y="city", x="%", color="Payment Mode", orientation="h", title="Payment Mode Mix by City (%)")
    fig.update_layout(height=480, yaxis_title=None, margin=dict(t=50, b=10))
    a.plotly_chart(fig, width="stretch")

    ins = completed.groupby("insurance_coverage")[["actual_fee_charged", "insurance_covered_amount", "patient_out_of_pocket"]].mean().round(0)
    ins.index = ["Uninsured" if i == "No" else "Insured" for i in ins.index]
    ins = ins.reset_index(names="Group").melt(id_vars="Group", var_name="Component", value_name="Avg ₹")
    fig = px.bar(ins, x="Group", y="Avg ₹", color="Component", barmode="group", title="Average Fee Split per Visit (₹)",
                 color_discrete_sequence=[GREY, TEAL, AMBER])
    fig.update_layout(height=480, xaxis_title=None, margin=dict(t=50, b=10))
    b.plotly_chart(fig, width="stretch")

# ================================================================ 6. DOCTORS
with tabs[5]:
    st.subheader("Doctor Utilisation & Service Quality")
    c = st.columns(4)
    c[0].metric("Avg Wait Time", f"{completed['wait_time_minutes'].mean():.1f} min")
    c[1].metric("Avg Consultation", f"{completed['consultation_duration_min'].mean():.1f} min")
    c[2].metric("Avg Utilisation", f"{completed['doctor_utilization_pct'].mean():.1f}%")
    c[3].metric("Avg Satisfaction", f"{completed['patient_satisfaction_score'].mean():.2f} / 5")

    a, b = st.columns(2)
    util = completed.groupby("specialty")["doctor_utilization_pct"].mean().reset_index(name="Utilisation %")
    a.plotly_chart(bar(util, "specialty", "Utilisation %", "Avg Doctor Utilisation by Specialty (%)", BLUE, horizontal=True), width="stretch")
    wait = completed.groupby("specialty")["wait_time_minutes"].mean().reset_index(name="Wait (min)")
    b.plotly_chart(bar(wait, "specialty", "Wait (min)", "Avg Wait Time by Specialty (min)", AMBER, horizontal=True), width="stretch")

    a, b = st.columns(2)
    wt = completed.groupby("time_of_day")["wait_time_minutes"].mean().reset_index(name="Wait (min)")
    a.plotly_chart(bar(wt, "time_of_day", "Wait (min)", "Avg Wait Time by Time of Day (min)", AMBER, order=TOD_ORDER), width="stretch")
    sat = completed.groupby("specialty")["patient_satisfaction_score"].mean().reset_index(name="Satisfaction")
    b.plotly_chart(bar(sat, "specialty", "Satisfaction", "Avg Satisfaction by Specialty", TEAL, horizontal=True, fmt=".2f"), width="stretch")

    sample = completed.sample(min(5000, len(completed)), random_state=1)
    corr = completed["consultation_duration_min"].corr(completed["patient_satisfaction_score"])
    fig = px.scatter(sample, x="consultation_duration_min", y="patient_satisfaction_score", opacity=0.2,
                     title=f"Consultation Duration vs Satisfaction (correlation = {corr:.2f})", color_discrete_sequence=[BLUE])
    fig.update_layout(height=400, margin=dict(t=50, b=10))
    st.plotly_chart(fig, width="stretch")

    st.markdown("#### Doctor Leaderboard")
    lb = (
        df.groupby(["doctor_id", "doctor_name", "specialty", "city", "experience_years", "rating"])
        .agg(Appointments=("appointment_id", "count"),
             NoShowPct=("no_show_flag", lambda s: s.mean() * 100),
             Revenue=("revenue_realized", "sum"))
        .reset_index()
    )
    comp = completed.groupby("doctor_id").agg(Wait=("wait_time_minutes", "mean"), Satisfaction=("patient_satisfaction_score", "mean"),
                                              Utilisation=("doctor_utilization_pct", "mean")).reset_index()
    lb = lb.merge(comp, on="doctor_id", how="left").drop(columns="doctor_id")
    sort_by = st.selectbox("Sort by", ["Revenue", "Appointments", "NoShowPct", "Satisfaction", "Wait", "Utilisation", "rating"])
    st.dataframe(lb.sort_values(sort_by, ascending=sort_by in ["NoShowPct", "Wait"]).round(1).head(50),
                 width="stretch", hide_index=True)

    a, b = st.columns(2)
    doctors["experience_group"] = pd.cut(doctors["experience_years"], bins=[0, 5, 10, 15, 20, 35],
                                         labels=["0-5 yrs", "6-10 yrs", "11-15 yrs", "16-20 yrs", "20+ yrs"])
    fee = doctors.groupby("experience_group", observed=True)["consultation_fee"].mean().reset_index(name="Avg Fee")
    a.plotly_chart(bar(fee, "experience_group", "Avg Fee", "Avg Consultation Fee by Doctor Experience (₹)", TEAL, fmt=",.0f", sort=False), width="stretch")
    fig = px.scatter(doctors, x="experience_years", y="consultation_fee", opacity=0.6, color_discrete_sequence=[BLUE],
                     title=f"Doctor Experience vs Fee (corr = {doctors['experience_years'].corr(doctors['consultation_fee']):.2f})")
    fig.update_layout(height=380, margin=dict(t=50, b=10))
    b.plotly_chart(fig, width="stretch")
