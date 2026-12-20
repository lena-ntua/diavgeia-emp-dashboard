"""
Παρατηρητήριο Αποφάσεων και Δαπανών ΕΜΠ
Dashboard με δεδομένα της Διαύγειας (dataset glossAPI/diavgeia).
"""

import time
import unicodedata

import pandas as pd
import plotly.express as px
import requests
import streamlit as st

st.set_page_config(
    page_title="Παρατηρητήριο Δαπανών ΕΜΠ",
    page_icon="🏛️",
    layout="wide",
)

# Επίσημες ονομασίες τύπων αποφάσεων, από το ανοικτό API της Διαύγειας:
# https://diavgeia.gov.gr/opendata/types.json (εδώ με πεζά γράμματα και τόνους).
TYPOI = {
    "Α.2": "Κανονιστική πράξη",
    "Α.3": "Εγκύκλιος",
    "Α.4": "Γνωμοδότηση",
    "Α.5": "Πρακτικά (Νομικού Συμβουλίου του Κράτους)",
    "Β.1.1": "Έγκριση προϋπολογισμού",
    "Β.1.2": "Επιτροπικό ένταλμα",
    "Β.1.3": "Ανάληψη υποχρέωσης",
    "Β.2.1": "Έγκριση δαπάνης",
    "Β.2.2": "Οριστικοποίηση πληρωμής",
    "Β.3": "Ισολογισμός – Απολογισμός",
    "Β.4": "Δωρεά - Επιχορήγηση",
    "Β.5": "Παραχώρηση χρήσης περιουσιακών στοιχείων",
    "Γ.2": "Πράξη που αφορά σε συλλογικό όργανο - επιτροπή - ομάδα εργασίας",
    "Γ.3.1": "Προκήρυξη πλήρωσης θέσεων",
    "Γ.3.2": "Πίνακες επιτυχόντων, διοριστέων & επιλαχόντων",
    "Γ.3.3": "Διορισμός",
    "Γ.3.4": "Σύμβαση",
    "Γ.3.5": "Υπηρεσιακή μεταβολή",
    "Γ.3.6": "Αθωωτική πειθαρχική απόφαση",
    "Δ.1": "Ανάθεση έργων / προμηθειών / υπηρεσιών / μελετών",
    "Δ.2.1": "Περίληψη διακήρυξης / Διακήρυξη",
    "Δ.2.2": "Κατακύρωση",
    "2.4.6.1": "Πράξεις χωροταξικού - πολεοδομικού περιεχομένου",
    "2.4.7.1": "Λοιπές ατομικές διοικητικές πράξεις",
    "100": "Πράξη που αφορά σε θέση γενικού - ειδικού γραμματέα - μονομελές όργανο",
}

# Ως δαπάνη μετράμε μόνο τις εγκρίσεις δαπάνης (Β.2.1). Η ίδια δαπάνη εμφανίζεται σε περισσότερες
# από μία αποφάσεις (π.χ. ανάληψη υποχρέωσης Β.1.3, έγκριση δαπάνης Β.2.1, οριστικοποίηση πληρωμής Β.2.2):
# αν τις μετρούσαμε όλες, το ίδιο ποσό θα μετριόταν πάνω από μία φορά.
TYPOS_DAPANIS = "Β.2.1"
SIMEIOSI_POSOU = (
    "Ποσό από τα δεδομένα της Διαύγειας - μπορεί να διαφέρει από το έγγραφο: σε ορισμένες αποφάσεις είναι "
    "πιθανότατα το καθαρό ποσό μετά τις κρατήσεις (φόρος, εισφορές), ενώ το έγγραφο γράφει το μικτό."
)


def xoris_tonous(keimeno):
    """Αφαιρεί τόνους/διαλυτικά και κάνει κεφαλαία, ώστε η αναζήτηση
    να βρίσκει π.χ. το «καθαριότητα» όταν ο χρήστης γράφει «ΚΑΘΑΡΙΟΤΗΤΑ»."""
    keimeno = unicodedata.normalize("NFD", str(keimeno))
    keimeno = "".join(c for c in keimeno if unicodedata.category(c) != "Mn")
    return keimeno.upper()


def euro(x):
    """Μορφή ποσού στα ελληνικά, π.χ. 1.234.567 €"""
    return f"{x:,.0f} €".replace(",", ".")


# cache_resource: τα δεδομένα φορτώνονται ΜΙΑ φορά και μοιράζονται σε όλους τους επισκέπτες.
# (Το cache_data έφτιαχνε νέο αντίγραφο σε κάθε κλικ κάθε επισκέπτη και γέμιζε τη μνήμη.)
# Ο υπόλοιπος κώδικας μόνο διαβάζει τον πίνακα, δεν τον αλλάζει.
@st.cache_resource
def fortosi():
    df = pd.read_parquet("emp_apofaseis.parquet")
    df["imerominia"] = pd.to_datetime(df["imerominia"])
    df["perigrafi_typou"] = df["typos"].map(TYPOI).fillna(df["typos"])
    df["minas"] = df["imerominia"].dt.to_period("M").dt.to_timestamp()
    df["thema_anazitisi"] = df["thema"].fillna("").map(xoris_tonous)

    # Ο ίδιος ανάδοχος εμφανίζεται με λίγο διαφορετικά ονόματα (π.χ. «Δ.Ο.Υ.» / «Δ.Ο.Υ»).
    # Τους ενώνουμε με βάση τον ΑΦΜ (όπου υπάρχει έγκυρος) και κρατάμε το πιο συχνό όνομα.
    onoma = df["anadoxos"].fillna("").str.strip()
    onoma = onoma.where(onoma.str.contains(r"[A-Za-zΑ-Ωα-ωΆ-Ώά-ώ]", regex=True), "")  # «---» κ.λπ. = χωρίς όνομα
    afm = df["afm_anadoxou"].fillna("").astype(str).str.strip()
    kleidi = afm.where(afm.str.fullmatch(r"\d{9}") & (afm != "000000000"), "ΟΝΟΜΑ:" + onoma)
    kyrio_onoma = (
        pd.DataFrame({"k": kleidi, "o": onoma})[onoma != ""]
        .groupby("k")["o"].agg(lambda x: x.value_counts().index[0])
    )
    df["anadoxos_enomenos"] = kleidi.map(kyrio_onoma).where(onoma != "")

    # Πληρωμές προς τη ΔΟΥ και τον ΕΦΚΑ είναι φόροι/εισφορές, όχι προμηθευτές.
    df["foros_eisfora"] = onoma.str.match(
        r"^(ΔΗΜΟΣΙΑ ΟΙΚΟΝΟΜΙΚΗ ΥΠΗΡΕΣΙΑ|Δ\.?Ο\.?Υ\.?\s|e-?ΕΦΚΑ|Ε\.?Φ\.?Κ\.?Α\.?\b|ΕΝΙΑΙΟΣ ΦΟΡΕΑΣ ΚΟΙΝΩΝΙΚΗΣ)"
    ) | onoma.isin(["ΕΦΚΑ", "e-ΕΦΚΑ", "Ε.Φ.Κ.Α."])
    return df.drop(columns=["afm_anadoxou"])  # ο ΑΦΜ χρειάζεται μόνο για την ένωση των ονομάτων


@st.cache_resource
def keimena():
    """Τα κείμενα των εγκρίσεων δαπάνης (Β.2.1) και των αναθέσεων (Δ.1), για τις περιλήψεις."""
    k = pd.read_parquet("emp_keimena.parquet")
    return dict(zip(k["ada"], k["keimeno"]))


ODIGIES_LLM = """Είσαι βοηθός που εξηγεί αποφάσεις της ελληνικής δημόσιας διοίκησης σε απλούς πολίτες.
Διάβασε την παρακάτω απόφαση του Εθνικού Μετσόβιου Πολυτεχνείου από τη Διαύγεια και γράψε
περίληψη 3-4 προτάσεων σε απλά, καθημερινά ελληνικά, χωρίς νομικούς όρους. Πες:
- τι αποφασίστηκε,
- ποιος πληρώνεται (δικαιούχος ή ανάδοχος),
- πόσα χρήματα,
- για ποιο σκοπό.
Χρησιμοποίησε ΜΟΝΟ πληροφορίες που υπάρχουν στο κείμενο. Αν κάτι δεν αναφέρεται, γράψε ότι δεν αναφέρεται.
Μην προσθέτεις εισαγωγή ή επίλογο.

ΘΕΜΑ: {thema}

ΚΕΙΜΕΝΟ ΑΠΟΦΑΣΗΣ:
{keimeno}"""


@st.cache_data(show_spinner=False, ttl=60 * 60 * 24 * 7, max_entries=300)
def perilipsi(ada, thema, keimeno):
    """Στέλνει την απόφαση στο Google Gemini και επιστρέφει περίληψη.
    Κρατά τις απαντήσεις μία εβδομάδα, για να μην ξοδεύεται το δωρεάν όριο."""
    kleidi = st.secrets["GEMINI_API_KEY"]
    # Πρώτα το βασικό μοντέλο· αν είναι φορτωμένο, εναλλακτικά μοντέλα Flash
    montela = [st.secrets.get("GEMINI_MODEL", "gemini-3.8-flash"), "gemini-flash-latest", "gemini-flash-lite-latest"]
    keimeno_prompt = ODIGIES_LLM.format(thema=thema, keimeno=keimeno)
    teleftaio_lathos = "άγνωστο σφάλμα"

    for montelo in montela:
        for prospatheia in range(2):  # 2 προσπάθειες ανά μοντέλο
            try:
                apantisi = requests.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{montelo}:generateContent",
                    headers={"x-goog-api-key": kleidi},
                    json={"contents": [{"parts": [{"text": keimeno_prompt}]}]},
                    timeout=90,
                )
            except requests.RequestException:
                teleftaio_lathos = "δεν υπήρξε σύνδεση με το Gemini"
                time.sleep(2)
                continue
            if apantisi.status_code == 200:
                meri = apantisi.json()["candidates"][0]["content"]["parts"]
                return "".join(m.get("text", "") for m in meri if not m.get("thought")).strip()
            if apantisi.status_code in (400, 401, 403):
                raise RuntimeError("Το κλειδί του Gemini δεν έγινε δεκτό. Ελέγξτε τα Secrets της εφαρμογής.")
            if apantisi.status_code == 404:
                break  # το μοντέλο δεν υπάρχει → επόμενο μοντέλο
            # 429 (όριο) ή 5xx (φορτωμένος server): περιμένουμε λίγο και ξαναδοκιμάζουμε
            teleftaio_lathos = f"κωδικός {apantisi.status_code}"
            time.sleep(3 * (prospatheia + 1))

    raise RuntimeError(
        f"Η υπηρεσία Gemini είναι προσωρινά φορτωμένη ({teleftaio_lathos}). Δοκιμάστε ξανά σε λίγα λεπτά."
    )


df = fortosi()

# ---------------- Επικεφαλίδα ----------------
st.title("🏛️ Παρατηρητήριο Αποφάσεων και Δαπανών ΕΜΠ")
st.caption(
    "Αποφάσεις του Εθνικού Μετσόβιου Πολυτεχνείου στη Διαύγεια, 2022–2026. "
    "Πηγή: dataset glossAPI/diavgeia (CC BY 4.0)."
)

# ---------------- Φίλτρα (αριστερή στήλη) ----------------
st.sidebar.header("🔎 Φίλτρα")

elaxisti, megisti = df["imerominia"].min().date(), df["imerominia"].max().date()
periodos = st.sidebar.date_input(
    "Χρονική περίοδος",
    value=(elaxisti, megisti),
    min_value=elaxisti,
    max_value=megisti,
    format="DD/MM/YYYY",
)
if isinstance(periodos, tuple) and len(periodos) == 2:
    apo, eos = periodos
else:
    apo, eos = elaxisti, megisti

monades = ["Όλες"] + sorted(df["monada"].dropna().unique().tolist())
monada = st.sidebar.selectbox("Υπηρεσία του ΕΜΠ", monades)

lexi = st.sidebar.text_input("Αναζήτηση στο θέμα", placeholder="π.χ. προμήθεια, καθαριότητα")

# Εφαρμογή φίλτρων
fd = df[(df["imerominia"] >= pd.Timestamp(apo)) & (df["imerominia"] < pd.Timestamp(eos) + pd.Timedelta(days=1))]
if monada != "Όλες":
    fd = fd[fd["monada"] == monada]
if lexi:
    fd = fd[fd["thema_anazitisi"].str.contains(xoris_tonous(lexi), regex=False)]

egkriseis = fd[(fd["typos"] == TYPOS_DAPANIS) & fd["poso"].notna()]
pliromes = fd[(fd["typos"] == "Β.2.2") & fd["poso"].notna()]  # μόνο για σύγκριση, δεν μετρούν στις δαπάνες

# ---------------- Βασικοί αριθμοί ----------------
k1, k2, k3 = st.columns(3)
k1.metric("Αποφάσεις", f"{len(fd):,}".replace(",", "."))
k2.metric("Εγκρίσεις δαπάνης (Β.2.1)", f"{len(egkriseis):,}".replace(",", "."))
k3.metric("Συνολικό ποσό εγκρίσεων δαπάνης", euro(egkriseis["poso"].sum()), help=SIMEIOSI_POSOU)
k3.caption(SIMEIOSI_POSOU)

st.info(
    "ℹ️ **Πώς μετράμε τις δαπάνες:** μετράμε μόνο τις αποφάσεις τύπου *Έγκριση δαπάνης (Β.2.1)*. "
    "Η ίδια δαπάνη εμφανίζεται και σε άλλες αποφάσεις, π.χ. ως *Οριστικοποίηση πληρωμής (Β.2.2)* "
    "όταν πληρώνεται· αν τις μετρούσαμε κι αυτές, το ίδιο ποσό θα μετριόταν δύο φορές.  \n"
    f"📌 **Τι δεν είναι αυτό το ποσό:** για τα ίδια φίλτρα, οι οριστικοποιήσεις πληρωμής (Β.2.2) αθροίζουν "
    f"{euro(pliromes['poso'].sum())}, ενώ οι εγκρίσεις δαπάνης {euro(egkriseis['poso'].sum())}. "
    "Άρα το ποσό εδώ είναι το σύνολο των εγκρίσεων δαπάνης που υπάρχουν στα δεδομένα, "
    "**όχι το σύνολο των δαπανών του ΕΜΠ**.  \n"
    "⚠️ **Κενά στα δεδομένα:** το dataset δεν περιέχει όλους τους μήνες "
    "(π.χ. λείπουν οι πρώτοι μήνες του 2025 και μεγάλο μέρος του 2026). "
    "Μήνες με πολύ χαμηλές τιμές οφείλονται συνήθως σε αυτό και όχι σε πραγματική μείωση."
)

# ---------------- Γραφήματα ----------------
st.subheader("📈 Εγκρίσεις δαπάνης ανά μήνα (ποσό)")
ana_mina = egkriseis.groupby("minas", as_index=False)["poso"].sum()
gr1 = px.bar(
    ana_mina, x="minas", y="poso",
    labels={"minas": "Μήνας", "poso": "Ποσό (€)"},
)
gr1.update_traces(hovertemplate="%{x|%m/%Y}<br>%{y:,.0f} €<extra></extra>")
st.plotly_chart(gr1, width="stretch")

aristera, dexia = st.columns(2)

with aristera:
    st.subheader("🏆 Οι 10 μεγαλύτεροι δικαιούχοι εγκρίσεων δαπάνης")
    xoris_forous = st.checkbox(
        "Χωρίς φόρους και εισφορές (ΔΟΥ, ΕΦΚΑ)", value=True,
        help="Οι πληρωμές προς ΔΟΥ και ΕΦΚΑ είναι παρακρατήσεις φόρων και εισφορών, όχι αγορές από προμηθευτές.",
    )
    gia_top = egkriseis[~egkriseis["foros_eisfora"]] if xoris_forous else egkriseis
    top10 = (
        gia_top.dropna(subset=["anadoxos_enomenos"])
        .groupby("anadoxos_enomenos", as_index=False)["poso"].sum()
        .nlargest(10, "poso")
        .sort_values("poso")
    )
    top10["etiketa"] = top10["anadoxos_enomenos"].str.slice(0, 45)
    gr2 = px.bar(
        top10, x="poso", y="etiketa", orientation="h",
        labels={"poso": "Ποσό (€)", "etiketa": ""},
        hover_name="anadoxos_enomenos",
    )
    st.caption(
        "Άθροισμα των εγκρίσεων δαπάνης (Β.2.1) ανά δικαιούχο. Ο ίδιος δικαιούχος με διαφορετική "
        "γραφή του ονόματος μετριέται μία φορά (ένωση με βάση τον ΑΦΜ)."
    )
    gr2.update_traces(hovertemplate="%{hovertext}<br>%{x:,.0f} €<extra></extra>")
    st.plotly_chart(gr2, width="stretch")

with dexia:
    st.subheader("🗂️ Αποφάσεις ανά τύπο")
    ana_typo = fd["perigrafi_typou"].value_counts().head(10).sort_values().reset_index()
    ana_typo.columns = ["typos", "plithos"]
    ana_typo["etiketa"] = ana_typo["typos"].str.slice(0, 40)
    gr3 = px.bar(
        ana_typo, x="plithos", y="etiketa", orientation="h",
        labels={"plithos": "Πλήθος αποφάσεων", "etiketa": ""},
        hover_name="typos",
    )
    gr3.update_traces(hovertemplate="%{hovertext}<br>%{x:,} αποφάσεις<extra></extra>")
    st.caption("Ονομασίες τύπων από το ανοικτό API της Διαύγειας (types.json).")
    st.plotly_chart(gr3, width="stretch")

# ---------------- Πίνακας εγκρίσεων δαπάνης ----------------
st.subheader("📋 Οι εγκρίσεις δαπάνης αναλυτικά")
st.caption(
    "Ταξινομημένες από τη μεγαλύτερη. Πατήστε «Άνοιγμα» για να δείτε την απόφαση στη Διαύγεια. "
    + SIMEIOSI_POSOU
)

pinakas = egkriseis.sort_values("poso", ascending=False)[
    ["imerominia", "thema", "anadoxos", "poso", "monada", "ada"]
].rename(columns={"ada": "link"})
pinakas["link"] = "https://diavgeia.gov.gr/decision/view/" + pinakas["link"]
st.dataframe(
    pinakas,
    hide_index=True,
    width="stretch",
    column_config={
        "imerominia": st.column_config.DateColumn("Ημερομηνία", format="DD/MM/YYYY"),
        "thema": st.column_config.TextColumn("Θέμα", width="large"),
        "anadoxos": "Δικαιούχος / ανάδοχος",
        "poso": st.column_config.NumberColumn("Ποσό (€)", format="%.2f €", help=SIMEIOSI_POSOU),
        "monada": "Υπηρεσία",
        "link": st.column_config.LinkColumn("Διαύγεια", display_text="Άνοιγμα"),
    },
)

st.download_button(
    "⬇️ Λήψη των εγκρίσεων δαπάνης σε CSV",
    # Το αρχείο φτιάχνεται μόνο όταν πατηθεί το κουμπί (όχι σε κάθε κλικ), για λιγότερη μνήμη.
    lambda: pinakas.to_csv(index=False).encode("utf-8-sig"),
    file_name="egkriseis_dapanis_emp.csv",
    mime="text/csv",
    on_click="ignore",
)

# ---------------- Περίληψη με LLM ----------------
st.subheader("🤖 Περίληψη απόφασης σε απλή γλώσσα")

try:
    exei_kleidi = "GEMINI_API_KEY" in st.secrets
except Exception:  # δεν υπάρχει καθόλου αρχείο secrets
    exei_kleidi = False

if not exei_kleidi:
    st.info("Οι περιλήψεις δεν είναι διαθέσιμες: δεν έχει οριστεί κλειδί για το Google Gemini.")
else:
    kei = keimena()
    ada_xrista = st.text_input(
        "Γράψτε έναν ΑΔΑ (π.χ. ΨΟΩΑ46ΨΖΣ4-ΖΤΗ) ή αφήστε το κενό και διαλέξτε από τη λίστα:"
    ).strip().upper()
    if ada_xrista:
        diathesimes = df[(df["ada"] == ada_xrista) & df["ada"].isin(kei.keys())]
        if diathesimes.empty:
            st.warning("Δεν βρέθηκε έγκριση δαπάνης (Β.2.1) ή ανάθεση (Δ.1) με κείμενο για αυτόν τον ΑΔΑ.")
    else:
        diathesimes = egkriseis[egkriseis["ada"].isin(kei.keys())].sort_values("poso", ascending=False).head(500)
    if diathesimes.empty and not ada_xrista:
        st.write("Δεν υπάρχουν εγκρίσεις δαπάνης με κείμενο για τα φίλτρα που επιλέξατε.")
    elif not diathesimes.empty:
        etiketes = {
            r.ada: f"{r.imerominia:%d/%m/%Y} · {euro(r.poso) if pd.notna(r.poso) else '—'} · {str(r.thema)[:90]}"
            for r in diathesimes.itertuples()
        }
        ada = st.selectbox(
            "Επιλέξτε απόφαση (οι 500 μεγαλύτερες εγκρίσεις δαπάνης με βάση τα φίλτρα — μπορείτε και να πληκτρολογήσετε):",
            list(etiketes),
            format_func=etiketes.get,
        )
        epilogi = diathesimes[diathesimes["ada"] == ada].iloc[0]
        st.markdown(
            f"**ΑΔΑ:** {ada} · **Τύπος:** {epilogi['perigrafi_typou']} · "
            f"**Δικαιούχος / ανάδοχος:** {epilogi['anadoxos'] or '—'} · "
            f"**Ποσό:** {euro(epilogi['poso']) if pd.notna(epilogi['poso']) else '—'} · "
            f"[Η απόφαση στη Διαύγεια](https://diavgeia.gov.gr/decision/view/{ada})"
        )
        st.caption(SIMEIOSI_POSOU)
        if st.button("✨ Φτιάξε περίληψη", type="primary"):
            with st.spinner("Το Gemini διαβάζει την απόφαση..."):
                try:
                    st.success(perilipsi(ada, epilogi["thema"], kei[ada]))
                    st.caption(
                        "⚠️ Η περίληψη δημιουργήθηκε αυτόματα από τεχνητή νοημοσύνη (Google Gemini) "
                        "και μπορεί να περιέχει λάθη. Ελέγξτε πάντα την πρωτότυπη απόφαση."
                    )
                except Exception as e:
                    st.error(f"Δεν ήταν δυνατή η περίληψη: {e}")

# ---------------- Σχετικά ----------------
st.divider()
with st.expander("ℹ️ Σχετικά με την εφαρμογή και την αξιολόγησή της"):
    st.markdown(
        """
**Τι είναι:** Εργασία για το μάθημα «Σύγχρονες Διαδικτυακές Υπηρεσίες» του ΔΠΜΣ
«Τεχνο-Οικονομικά Συστήματα» (ΕΜΠ, 2026-27). Δείχνει τις αποφάσεις του ΕΜΠ στη Διαύγεια
για τα έτη 2022–2026 και εξηγεί με απλά λόγια όποια έγκριση δαπάνης διαλέξει ο χρήστης.

**Δεδομένα:** dataset [glossAPI/diavgeia](https://huggingface.co/datasets/glossAPI/diavgeia)
(άδεια CC BY 4.0), κωδικός φορέα ΕΜΠ στη Διαύγεια: 99203026.

**Αξιολόγηση** σε 20 τυχαίες εγκρίσεις δαπάνης (Β.2.1, 4 ανά έτος), με έλεγχο στην πρωτότυπη απόφαση στη Διαύγεια:

| Τι ελέγχθηκε | Αποτέλεσμα |
|---|---|
| Σωστό ποσό | 17 από 20 (85%) |
| Σωστός δικαιούχος / ανάδοχος | 20 από 20 (100%) |
| Ποιότητα περίληψης (1–5) | μέσος όρος 4,95 |

Στις 3 αποφάσεις με διαφορά ποσού, η εφαρμογή έδειχνε **μικρότερο** ποσό από το έγγραφο.
Το έγγραφο γράφει το **μικτό** ποσό. Οι διαφορές ταιριάζουν με τις συνήθεις κρατήσεις (φόρος
εισοδήματος 4% για αγαθά, 8% για υπηρεσίες, μαζί με μικρές εισφορές· φόρος και ασφαλιστικές εισφορές
για την αμοιβή), άρα η εφαρμογή δείχνει πιθανότατα το **καθαρό** ποσό. Τα έγγραφα δεν αναγράφουν τις κρατήσεις,
οπότε αυτό δεν μπορεί να επιβεβαιωθεί από το ίδιο το έγγραφο.

**Περιορισμοί:**
- Τα ποσά είναι εγκρίσεις δαπάνης (Β.2.1), όχι το σύνολο των δαπανών του ΕΜΠ: για όλη την περίοδο οι
  εγκρίσεις αθροίζουν περίπου 65 εκατ. €, ενώ οι οριστικοποιήσεις πληρωμής (Β.2.2) περίπου 280 εκατ. €.
- Το ποσό είναι σε ορισμένες αποφάσεις πιθανότατα καθαρό (μετά τις κρατήσεις) και μπορεί να διαφέρει από το έγγραφο.
- Λείπουν μήνες από το dataset (π.χ. Ιανουάριος–Μάρτιος 2025), άρα τα σύνολα 2025–2026 είναι μικρότερα από τα πραγματικά.
- Η εφαρμογή καλύπτει μόνο το ΕΜΠ.
- Οι περιλήψεις γράφονται από τεχνητή νοημοσύνη, που διαβάζει τους πρώτους 3.000 χαρακτήρες κάθε απόφασης.

**Κώδικας:** [github.com/lena-ntua/diavgeia-emp-dashboard](https://github.com/lena-ntua/diavgeia-emp-dashboard)
"""
    )
