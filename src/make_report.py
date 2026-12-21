from pathlib import Path
import json
import pandas as pd
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, Image, KeepTogether
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT=Path(__file__).resolve().parents[1]
O=ROOT/"outputs"
R=ROOT/"report";R.mkdir(exist_ok=True)
TMP=ROOT/"report/.charts";TMP.mkdir(exist_ok=True)
NAVY=colors.HexColor("#172E45");TEAL=colors.HexColor("#087F83");GRAY=colors.HexColor("#526576")
LIGHT=colors.HexColor("#EAF0F4")
styles=getSampleStyleSheet()
styles.add(ParagraphStyle(name="LabelZ",fontName="Helvetica-Bold",fontSize=9,leading=12,textColor=TEAL,spaceAfter=7))
styles.add(ParagraphStyle(name="TitleZ",fontName="Helvetica-Bold",fontSize=27,leading=31,textColor=NAVY,spaceAfter=12))
styles.add(ParagraphStyle(name="SectionZ",fontName="Helvetica-Bold",fontSize=16,leading=20,textColor=NAVY,spaceBefore=12,spaceAfter=7))
styles.add(ParagraphStyle(name="BodyZ",fontName="Helvetica",fontSize=10,leading=14,textColor=NAVY,spaceAfter=8))
styles.add(ParagraphStyle(name="SmallZ",fontName="Helvetica",fontSize=8.4,leading=11,textColor=GRAY,spaceAfter=7))
styles.add(ParagraphStyle(name="CellZ",fontName="Helvetica",fontSize=8.8,leading=11,textColor=NAVY))
styles.add(ParagraphStyle(name="HeadCellZ",fontName="Helvetica-Bold",fontSize=8.8,leading=11,textColor=colors.white))
def p(s,style="BodyZ"): return Paragraph(str(s),styles[style])
def table(rows,widths):
    data=[[p(v,"HeadCellZ" if i==0 else "CellZ") for v in row] for i,row in enumerate(rows)]
    t=Table(data,colWidths=widths,repeatRows=1,hAlign="LEFT")
    t.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),NAVY),("ROWBACKGROUNDS",(0,1),(-1,-1),[colors.white,LIGHT]),
                           ("VALIGN",(0,0),(-1,-1),"TOP"),("TOPPADDING",(0,0),(-1,-1),6),("BOTTOMPADDING",(0,0),(-1,-1),6),
                           ("LEFTPADDING",(0,0),(-1,-1),7),("RIGHTPADDING",(0,0),(-1,-1),7)]))
    return t
def head(k,t,sub=None):
    return [p(k,"LabelZ"),p(t,"TitleZ")]+([p(sub,"SmallZ")] if sub else [])
def sec(s): return p(s,"SectionZ")
def footer(c,doc):
    w,h=A4;c.setStrokeColor(colors.HexColor("#D2DEE6"));c.line(42,37,w-42,37)
    c.setFont("Helvetica",8);c.setFillColor(GRAY);c.drawString(42,24,"ZIP P T O  /  NIGHT OWL   |   ANALYTICAL REVIEW")
    c.drawRightString(w-42,24,str(doc.page))
def build(path,story):
    doc=SimpleDocTemplate(str(path),pagesize=A4,rightMargin=42,leftMargin=42,topMargin=42,bottomMargin=49)
    doc.build(story,onFirstPage=footer,onLaterPages=footer)
def chart_city(e):
    x=e[(e.city!="All cities") & (e.hour_band=="Night")].sort_values("cm_per_order")
    fig,ax=plt.subplots(figsize=(7.5,2.8))
    bars=ax.barh(x.city,x.cm_per_order,color=["#bd5a50","#bd5a50","#e6a36b","#417b80"])
    ax.axvline(0,color="#172e45",lw=1)
    ax.set_xlim(-65,6);ax.set_xlabel("INR per night order")
    for b,v in zip(bars,x.cm_per_order):ax.text(v-1,b.get_y()+b.get_height()/2,f"{v:.2f}",ha="right",va="center",fontsize=10,color="#172e45")
    ax.spines[["top","right","left"]].set_visible(False);ax.grid(axis="x",alpha=.13);ax.set_axisbelow(True)
    fig.tight_layout();fig.savefig(TMP/"city.png",dpi=150);plt.close(fig)
def chart_week(w):
    fig,ax=plt.subplots(figsize=(7.5,2.8))
    ax.errorbar(w.week,w.difference,yerr=[w.difference-w.ci_low,w.ci_high-w.difference],fmt="o-",color="#087f83",capsize=3)
    ax.axhline(0,color="#172e45",lw=.8,ls="--")
    ax.set_xticks(range(1,9));ax.set_xlabel("Weeks since launch");ax.set_ylabel("Extra night orders / user")
    ax.spines[["top","right"]].set_visible(False);ax.grid(axis="y",alpha=.2)
    fig.tight_layout();fig.savefig(TMP/"weekly.png",dpi=150);plt.close(fig)

e=pd.read_csv(O/"unit_economics.csv");w=pd.read_csv(O/"experiment_weekly.csv")
chart_city(e);chart_week(w)
n=e[(e.city=="All cities")&(e.hour_band=="Night")].iloc[0];d=e[(e.city=="All cities")&(e.hour_band=="Day")].iloc[0]
var=n.cm+n.store_cost; break_even=n.store_cost/(var/n.orders)
def memo():
    a=head("CFO MEMO  /  21 DEC 2026","Night delivery needs a narrower pilot",
           "To: CFO and Growth leadership | From: Vivek Verma | Analysis period: 28 Sep - 22 Nov 2026")
    a+=[p("<b>Decision:</b> Do not scale overnight delivery or retain blanket free delivery. Keep a time-bound, paid-delivery pilot in Bengaluru and Mumbai; evaluate consolidation of Gurugram and Hyderabad's overnight coverage before another expansion decision."),
        table([["Night orders","Night CM / order","Day CM / order"],["29,343","INR -21.52","INR +97.17"]],[170,170,170]),
        sec("Three pieces of evidence"),
        p("<b>1. Nights lose money:</b> INR 6.32 lakh contribution loss after INR 20.61 lakh of fixed night-store costs. All four cities are negative. Bengaluru is close to break-even (-1.77/order); Hyderabad (-52.14) and Gurugram (-50.65) need the most attention."),
        p("<b>2. Free delivery drives frequency, not clear conversion:</b> +14.85% night orders per assigned user (95% CI for absolute effect: +0.067 to +0.126); conversion difference is +0.35 percentage points (95% CI: -0.43 to +1.14). Variable contribution falls INR 12.48 per assigned user, before allocated fixed costs. Weekly lift fades from 36.6% to approximately zero."),
        p("<b>3. Demand is real, but not yet profitable:</b> 85.72% of night purchasers ordered at least twice and on-time delivery is 80.31% (day: 66.58%). Night AOV is INR 475.08 versus day INR 575.30; refund rate is higher (2.72% versus 1.81%)."),
        sec("Actions and risks"),
        p("For the next four weeks, test a paid/threshold-based fee against control, and test store consolidation separately. At unchanged variable contribution/order, full-footprint break-even needs about "+f"{break_even:,.0f} night orders over eight weeks, versus 29,343 observed."+" Track CM, fulfilled demand, conversion, on-time and repeat; predefine minimum detectable effect and stop rules."),
        p("Risks: demand could migrate to day or competitors if coverage shrinks; fixed cost may not be fully avoidable; the experiment identifies a fee-policy effect, not the causal effect of launching nights. Monitor spillovers and service availability. Refund accounting is a sensitivity, not an undocumented change to source definitions.","SmallZ")]
    return a
story=memo()+[PageBreak()]
story+=head("01  /  DATA QUALITY","One order, one usable record",
            "Source: challenge dataset v1.1. IDs reconciled only after standardization; financial rows were not dropped.")
story+=[table([["Stage","Rows affected","Rows remaining"],["Raw order rows","-","340,249"],["Exact duplicates","1,133","339,116"],["Equivalent order IDs after normalization","2,569","336,547"],["Test orders","900","335,647"],["Cancelled orders","8,661","326,986"],["Refund rows linked to parent order","10,005","316,981"]],[260,125,125]),
        sec("Other issues and their treatment"),
        table([["Issue","Evidence and fix"],["City labels","13 raw labels; 102,359 rows changed. Trim, lowercase and map aliases; verify against store city. Final: 4 cities."],["UTC and IST","102,224 raw UTC rows (legacy_pos). Convert +05:30; app times already IST. 17,677 UTC rows after exact dedup changed night/day classification."],["Refunds","10,005 unique negative rows with -R IDs; link to original delivered order, sum as positive refund amount. Zero orphans; no cancellations counted."],["Missing values","280,899 raw missing promo codes are allowed. 18,921 missing delivery times are non-delivered records. Zero missing minutes in final eligible orders."],["Calendar and dimensions","All delivered order IDs unique; assigned customer, store and rider keys verified. 16 enabled stores x 56 nights = 896 store-nights; zero empty store-nights in this data."]],[135,375]),
        p("Time window: night is 00:00 inclusive to 04:00 exclusive IST. Orders on or after 28 September 2026 are post-launch. Source orders span 16 weeks; refund attribution uses parent order timestamp, not refund event date.","SmallZ"),PageBreak()]
story+=head("02  /  UNIT ECONOMICS","The fixed-cost gap explains the loss","Post-launch; INR unless noted. Source cost sheet used without changing its revenue definition.")
rows=[["Component","Night","Day"]]
for name,col in [("Delivered orders","orders"),("Gross GMV","gmv"),("Discounts","discounts"),("Delivery fees","fees"),("Net revenue","net_revenue"),("Rider cost","rider_cost"),("Packaging cost","packaging_cost"),("Store cost","store_cost"),("Contribution margin","cm"),("CM per order","cm_per_order")]:
    rows.append([name,f"{n[col]:,.2f}",f"{d[col]:,.2f}"])
story+=[table(rows,[205,152,153]),p("Net revenue = 22% x (GMV - discount) + delivery fee. CM = net revenue - rider cost - packaging - night-store cost. Night-store costs cover every enabled store-date, including zero-order nights. Night variable CM is INR "+f"{var/n.orders:.2f}/order, versus fixed INR {n.store_cost/n.orders:.2f}/order.","SmallZ"),
        Image(str(TMP/"city.png"),width=505,height=188),
        p("Refund sensitivity: deducting 22% of refunded GMV from goods margin changes night CM/order to INR -24.36 and day to INR +94.88. The decision is unchanged. Primary answers follow the explicit cost-sheet formula.","SmallZ"),PageBreak()]
story+=head("03  /  BUSINESS QUESTIONS","Results at a glance","Exact runnable SQL and full precision results: outputs/answer_table.csv, outputs/answer_table.md and sql/questions.sql.")
story+=[table([["Q","Answer"],["1. Delivered orders","316,981 (all 16 weeks)"],["2. Ranked net GMV","1 Bengaluru: INR 32,123,771.74; 2 Mumbai: INR 29,164,027.49; 3 Gurugram: INR 17,017,372.66; 4 Hyderabad: INR 16,815,852.52"],["3. Night share","16.89% (29,343 / 173,726)"],["4. AOV","Night 475.08; day 575.30"],["5. On-time","Night 80.31%; day 66.58%"],["6. CM per order","Night -21.52; day +97.17"],["7. Worst city","Hyderabad: -52.14 per night order"],["8. Night repeat rate","85.72% (7,687 of 8,968 customers)"],["9. Refund rate","Night 2.72%; day 1.81%"],["10. Duplicates","3,702 raw rows removed"],["11. UTC rows","102,224 raw rows"],["12. Experiment","Free delivery 0.746706 vs control 0.650129 night orders per assigned user; +14.855% lift"]],[165,345]),
        sec("Measurement rules"),
        p("Gross order value is used for AOV; refund rate is refunded GMV / gross GMV. Repeat rate is customers with two or more night orders divided by customers with at least one. Delivery is on time when delivered minutes <= promised minutes. All questions are post-launch except Q1, Q10 and Q11."),
        p("The attachment answer table includes each executable SQL statement and its resulting values. The SQLite database is regenerated from the original data with src/prepare.py.","SmallZ"),PageBreak()]
story+=head("04  /  EXPERIMENT","The offer lifts orders, not economics","Free delivery: 21,098 assigned users. Control: 20,902. Intent-to-treat, including non-buyers.")
story+=[table([["Outcome","Free delivery","Control","Effect (95% CI)","p-value"],["Conversion","21.53%","21.18%","+0.35 pp (-0.43, 1.14)","0.377"],["Orders/user","0.7467","0.6501","+0.0966 (0.0670, 0.1262)","1.66e-10"],["AOV (INR)","475.54","474.54","+0.99 (-4.21, 6.19)","0.708"],["Variable CM/user","27.82","40.30","-12.48 (-14.16, -10.80)","5.50e-48"],["Full CM/user","-24.58","-5.41","-19.17 (-20.50, -17.84)","4.88e-174"],["Full CM/order","-32.91","-8.31","-24.60 (-26.17, -23.03)","6.34e-207"]],[110,77,73,177,73]),
        p("<b>Randomization checks:</b> sample-ratio mismatch p=0.339; city balance chi-square p=0.492. Pre-launch orders/user SMD=-0.002, GMV/user SMD=-0.006. No obvious imbalance, not proof of perfect randomization. All assigned users appear in the customer file; treatment night delivery fee = 0, control = 25."),
        Image(str(TMP/"weekly.png"),width=505,height=188),
        p("<b>Novelty:</b> week 1 lift +36.6%, week 8 -0.03%. Early (weeks 1-2) versus late (weeks 7-8) effect declines by 0.0222 orders/user/week (95% CI -0.0279 to -0.0165; p=2.35e-14). Contrast uses the same users across time."),
        p("Means use Welch user-level tests; ratio metrics use user-clustered delta-method standard errors; 95% intervals are pointwise. Frequency is the primary outcome; other metrics are exploratory. Shared fixed costs depend on realized volume; variable CM is the cleaner policy metric. Unobserved spillovers and interference remain possible.","SmallZ"),PageBreak()]
story+=head("05  /  BONUS AND VALIDATION","Habit signals are not causal proof")
story+=[sec("Day demand"),table([["Group","Users","Pre day orders/user","Post day orders/user","Change"],["Night users","8,968","3.454","3.439","-0.015"],["Non-night users","33,032","3.399","3.437","+0.038"]],[105,78,112,130,85]),
        p("Night users start with slightly higher daytime demand but do not increase it relative to their own baseline. Self-selection and classification using post-launch activity prevent a causal conclusion. Randomized free delivery changes day orders/user by +0.033 (95% CI -0.026 to +0.091; p=0.275)."),
        sec("Four-week night demand forecast"),table([["Model","Rolling one-week-ahead MAE"],["Last observed week","90.2 orders"],["Mean last three weeks","100.7 orders"],["Linear trend","118.4 orders"]],[255,255]),
        p("With only eight post-launch weeks, use the last observed week (3,538 orders) as the forecast for each next four weeks. Scenario range 3,307-3,769 based on maximum historical validation error (not a statistical interval). Forecast assumes unchanged fee, hours and store footprint."),
        sec("Validation and AI judgment"),
        p("AI assisted exploratory code, query drafting and dashboard implementation. The first city mapping missed trailing spaces: a non-null assertion failed. Inspecting distinct raw strings revealed 'bengaluru ' and 'hyderabad '; stripping whitespace before mapping fixed the error. Exact duplicates alone were also insufficient; normalized business fields were verified for all repeated IDs."),
        p("Independent SQL/dashboard metric parity tests passed, including band and city totals. Financial allocation reconciles to INR 2,060,800; the cleaning funnel exactly balances raw to delivered rows. Queries and transformations are reproducible from the supplied files."),
        p("Limitations: only eight post-launch weeks; no session/impression data, so conversion is assigned-user purchase incidence. No measure of non-delivered demand or true incremental night launch impact. Cost sheet does not specify overhead or detailed refund accounting; forecast and intervention recommendations require operational validation.","SmallZ")]
build(R/"zippto_night_owl_report.pdf",story)
build(R/"cfo_memo.pdf",memo())
