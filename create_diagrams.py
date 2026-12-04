"""
create_diagrams.py
------------------
Generates the System Architecture diagram where EVERY box is explained
in SHORT, EASY-TO-READ SENTENCES in plain English.
"""

import os
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patches as patches

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ARCH_PATH = os.path.join(BASE_DIR, "system_architecture.png")
FLOW_PATH = os.path.join(BASE_DIR, "system_flowchart.png")


def draw_architecture():
    fig, ax = plt.subplots(figsize=(13.33, 5.6), dpi=300)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis('off')
    fig.patch.set_facecolor('#F8FAFC')
    
    # Title Banner
    ax.text(50, 95.5, "System Architecture: How the AI Works in 4 Simple Steps", 
            ha='center', va='center', fontsize=17, fontweight='bold', color='#0F172A', fontfamily='sans-serif')
    ax.text(50, 91.2, "Each box below explains what happens in very simple, plain English", 
            ha='center', va='center', fontsize=11.5, color='#475569', fontfamily='sans-serif')

    # 4 Main Stage Boxes
    stages = [
        {
            "x": 2, "w": 22,
            "title": "1. DATA INPUT",
            "what_it_does": "Takes 3 days of meter data",
            "bg": "#EFF6FF", "border": "#3B82F6", "badge": "#1D4ED8",
            "sentences": [
                "Takes 4,200 real meter readings.",
                "From Bareilly, Uttar Pradesh.",
                "Records power, voltage & current.",
                "Notes hour, day & weekend.",
                "Looks at past 3 days of habits.",
                "Prepares clean data for the AI."
            ]
        },
        {
            "x": 26.5, "w": 22.5,
            "title": "2. AI BRAIN (LSTM)",
            "what_it_does": "Predicts next hour's power",
            "bg": "#F5F3FF", "border": "#8B5CF6", "badge": "#6D28D9",
            "sentences": [
                "Uses a 2-layer LSTM network.",
                "Has 64 memory cells for habits.",
                "Learns morning & night routines.",
                "Stops AI from memorizing answers.",
                "Calculates the power wave.",
                "Outputs next hour power (kW)."
            ]
        },
        {
            "x": 51.5, "w": 23.5,
            "title": "3. SMART LOSS [NOVELTY]",
            "what_it_does": "Calculates bill & stops shock",
            "bg": "#ECFDF5", "border": "#10B981", "badge": "#047857",
            "sentences": [
                "Checks power accuracy in kW.",
                "Converts power into Rupees (₹).",
                "Checks the 100-unit price slab.",
                "Punishes AI if it lies near 100!",
                "Prevents surprise price jumps.",
                "Teaches AI to protect bills."
            ]
        },
        {
            "x": 77.5, "w": 20.5,
            "title": "4. WEB SCREEN",
            "what_it_does": "Shows live forecast & alerts",
            "bg": "#FFFBEB", "border": "#F59E0B", "badge": "#B45309",
            "sentences": [
                "Clean web app (Streamlit).",
                "Shows real vs predicted graph.",
                "Shows weekly bills in Rupees (₹).",
                "Gives 100% Protected alert.",
                "Guarantees correct price slab.",
                "Cuts bill shock risk by 21.4%."
            ]
        }
    ]

    for st in stages:
        # Outer Card
        box = patches.FancyBboxPatch(
            (st["x"], 10.5), st["w"], 76,
            boxstyle="round,pad=1.0,rounding_size=2.5",
            facecolor=st["bg"], edgecolor=st["border"], linewidth=2.0
        )
        ax.add_patch(box)
        
        # Header Badge
        header_box = patches.FancyBboxPatch(
            (st["x"] + 0.6, 75.0), st["w"] - 1.2, 9.5,
            boxstyle="round,pad=0.8,rounding_size=1.5",
            facecolor=st["badge"], edgecolor="none"
        )
        ax.add_patch(header_box)
        ax.text(st["x"] + st["w"]/2, 80.8, st["title"],
                ha='center', va='center', fontsize=11, fontweight='bold', color='#FFFFFF', fontfamily='sans-serif')
        ax.text(st["x"] + st["w"]/2, 76.8, st["what_it_does"],
                ha='center', va='center', fontsize=9.2, fontweight='bold', color='#FEF08A' if 'NOVELTY' in st["title"] else '#E0F2FE', fontfamily='sans-serif')
        
        # Sentences inside box
        y_pos = 68.0
        for sent in st["sentences"]:
            # bullet checkmark or dot
            ax.plot(st["x"] + 1.8, y_pos, marker='o', markersize=4.2, color=st["badge"])
            ax.text(st["x"] + 3.4, y_pos, sent,
                    ha='left', va='center', fontsize=9.2, fontweight='500', color='#0F172A', fontfamily='sans-serif')
            y_pos -= 9.6

    # Arrows between stages
    arrow_props = dict(facecolor='#0F172A', edgecolor='#0F172A', width=2.0, headwidth=7.5, headlength=6.5)
    ax.annotate('', xy=(26.2, 48), xytext=(24.2, 48), arrowprops=arrow_props)
    ax.annotate('', xy=(51.2, 48), xytext=(49.2, 48), arrowprops=arrow_props)
    ax.annotate('', xy=(77.2, 48), xytext=(75.2, 48), arrowprops=arrow_props)

    # Bottom summary banner
    banner_box = patches.FancyBboxPatch(
        (2, 2.0), 96, 6.5,
        boxstyle="round,pad=0.8,rounding_size=1.5",
        facecolor="#0F172A", edgecolor="none"
    )
    ax.add_patch(banner_box)
    ax.text(50, 5.2, "Simple Summary: Real Meter Data ➔ AI Predicts Power ➔ Checks Bill in Rupees ➔ Gives Safe Alert on Screen",
            ha='center', va='center', fontsize=10.5, fontweight='bold', color='#F8FAFC', fontfamily='sans-serif')

    plt.tight_layout()
    plt.savefig(ARCH_PATH, dpi=300, bbox_inches='tight', facecolor=fig.get_facecolor(), edgecolor='none')
    plt.close()
    print("Saved easy architecture diagram with small sentences:", ARCH_PATH)


def draw_flowchart():
    fig, ax = plt.subplots(figsize=(13.33, 5.5), dpi=300)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis('off')
    fig.patch.set_facecolor('#F8FAFC')
    
    # Title Banner in simple English
    ax.text(50, 94.5, "Process Flowchart: Step-by-Step Decision Flow", 
            ha='center', va='center', fontsize=17, fontweight='bold', color='#0F172A', fontfamily='sans-serif')
    ax.text(50, 90.0, "How the AI makes decisions from start to finish", 
            ha='center', va='center', fontsize=11.5, color='#64748B', fontfamily='sans-serif')

    steps = [
        {"x": 2, "y": 42, "w": 12, "h": 28, "title": "START", "sub": "Smart Meter Data\n(Bareilly, UP)", "color": "#0284C7", "shape": "oval"},
        {"x": 16.5, "y": 38, "w": 15, "h": 36, "title": "Past 3 Days", "sub": "Takes 72h history\nHour, day & weekend", "color": "#4F46E5", "shape": "rect"},
        {"x": 34, "y": 38, "w": 16, "h": 36, "title": "LSTM AI Brain", "sub": "Learns daily habits\nPredicts next hour kW", "color": "#7C3AED", "shape": "rect"},
        {"x": 52.5, "y": 36, "w": 16, "h": 40, "title": "Smart Bill Loss", "sub": "Power error in kW +\nBill error in Rupees (₹)", "color": "#059669", "shape": "rect"},
        {"x": 71, "y": 33, "w": 13, "h": 46, "title": "Near Slab\nLimit?", "sub": "e.g. 100 Units?", "color": "#D97706", "shape": "diamond"},
        {"x": 86.5, "y": 42, "w": 11.5, "h": 28, "title": "FINISH", "sub": "Safe Bill Alert\non Web Screen", "color": "#16A34A", "shape": "oval"}
    ]

    for st in steps:
        if st["shape"] == "oval":
            box = patches.FancyBboxPatch(
                (st["x"], st["y"]), st["w"], st["h"],
                boxstyle="round,pad=1.0,rounding_size=10.0",
                facecolor=st["color"], edgecolor="none"
            )
            ax.add_patch(box)
            ax.text(st["x"] + st["w"]/2, st["y"] + st["h"]/2 + 3, st["title"],
                    ha='center', va='center', fontsize=12, fontweight='bold', color='#FFFFFF')
            ax.text(st["x"] + st["w"]/2, st["y"] + st["h"]/2 - 5, st["sub"],
                    ha='center', va='center', fontsize=8.5, color='#E0F2FE')
        elif st["shape"] == "diamond":
            x_mid = st["x"] + st["w"]/2
            y_mid = st["y"] + st["h"]/2
            diamond = patches.Polygon([
                [x_mid, st["y"] + st["h"]],
                [st["x"] + st["w"], y_mid],
                [x_mid, st["y"]],
                [st["x"], y_mid]
            ], closed=True, facecolor=st["color"], edgecolor="none")
            ax.add_patch(diamond)
            ax.text(x_mid, y_mid + 4, st["title"],
                    ha='center', va='center', fontsize=10.5, fontweight='bold', color='#FFFFFF', multialignment='center')
            ax.text(x_mid, y_mid - 8, st["sub"],
                    ha='center', va='center', fontsize=8, color='#FEF3C7')
        else:
            box = patches.FancyBboxPatch(
                (st["x"], st["y"]), st["w"], st["h"],
                boxstyle="round,pad=1.0,rounding_size=2.0",
                facecolor=st["color"], edgecolor="none"
            )
            ax.add_patch(box)
            ax.text(st["x"] + st["w"]/2, st["y"] + st["h"] - 8, st["title"],
                    ha='center', va='center', fontsize=12, fontweight='bold', color='#FFFFFF')
            ax.text(st["x"] + st["w"]/2, st["y"] + 11, st["sub"],
                    ha='center', va='center', fontsize=9, color='#EDE9FE', multialignment='center')

    # Main Sequential Arrows
    arrow_props = dict(facecolor='#0F172A', edgecolor='#0F172A', width=2.0, headwidth=7.0, headlength=6.0)
    ax.annotate('', xy=(16.0, 56), xytext=(14.2, 56), arrowprops=arrow_props)
    ax.annotate('', xy=(33.5, 56), xytext=(31.8, 56), arrowprops=arrow_props)
    ax.annotate('', xy=(52.0, 56), xytext=(50.2, 56), arrowprops=arrow_props)
    ax.annotate('', xy=(70.5, 56), xytext=(68.8, 56), arrowprops=arrow_props)
    ax.annotate('', xy=(86.0, 56), xytext=(84.2, 56), arrowprops=arrow_props)

    # Decision branch: YES
    box_barrier = patches.FancyBboxPatch(
        (56, 12), 26, 14,
        boxstyle="round,pad=0.8,rounding_size=2.0",
        facecolor="#DC2626", edgecolor="none"
    )
    ax.add_patch(box_barrier)
    ax.text(69, 19, "SLAB SAFETY BARRIER\nPunishes AI if it gives false hope under 100!",
            ha='center', va='center', fontsize=9.5, fontweight='bold', color='#FFFFFF', multialignment='center')

    ax.annotate('', xy=(73, 26.5), xytext=(75, 33), arrowprops=dict(facecolor='#DC2626', edgecolor='#DC2626', width=1.8, headwidth=6, headlength=5))
    ax.text(76, 29, "YES", fontsize=9, fontweight='bold', color='#DC2626')

    ax.annotate('', xy=(42, 37.5), xytext=(56, 19), arrowprops=dict(facecolor='#DC2626', edgecolor='#DC2626', width=1.8, headwidth=6, headlength=5))
    ax.text(43, 23, "AI Learns from Penalty", fontsize=8.5, fontweight='bold', color='#DC2626')

    plt.tight_layout()
    plt.savefig(FLOW_PATH, dpi=300, bbox_inches='tight', facecolor=fig.get_facecolor(), edgecolor='none')
    plt.close()
    print("Saved easy flowchart diagram:", FLOW_PATH)


if __name__ == "__main__":
    draw_architecture()
    draw_flowchart()
