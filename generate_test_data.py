"""Generate diverse test files for Omnisearch demo."""
import os
import subprocess
from pathlib import Path
from google import genai
from google.genai import types
from dotenv import load_dotenv

load_dotenv()
client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

OUT = Path("sample_data")
OUT.mkdir(exist_ok=True)


# ── PDFs ──────────────────────────────────────────────────────────

def make_pdfs():
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.units import inch
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib import colors

    styles = getSampleStyleSheet()

    # PDF 1: Financial report with table
    doc = SimpleDocTemplate(str(OUT / "q3_financial_report.pdf"), pagesize=letter)
    elements = []
    elements.append(Paragraph("Q3 2025 Financial Report", styles["Title"]))
    elements.append(Spacer(1, 0.3 * inch))
    elements.append(Paragraph(
        "Revenue declined 12% quarter-over-quarter, driven primarily by SMB segment "
        "churn. Enterprise segment showed resilience with 8% growth. Operating expenses "
        "were reduced by 5% through headcount optimization.",
        styles["BodyText"],
    ))
    elements.append(Spacer(1, 0.2 * inch))

    data = [
        ["Metric", "Q2 2025", "Q3 2025", "Change"],
        ["Total Revenue", "$4.8M", "$4.2M", "-12%"],
        ["Enterprise Revenue", "$2.5M", "$2.7M", "+8%"],
        ["SMB Revenue", "$2.3M", "$1.5M", "-25%"],
        ["Gross Margin", "72%", "70%", "-2pp"],
        ["Operating Expenses", "$3.1M", "$2.95M", "-5%"],
        ["Net Burn", "$1.2M", "$1.1M", "-8%"],
        ["Runway (months)", "16", "14", "-2"],
    ]
    table = Table(data, colWidths=[2 * inch, 1.2 * inch, 1.2 * inch, 1 * inch])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1a1a2e")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f0f0f5")]),
    ]))
    elements.append(table)
    doc.build(elements)
    print("  Created q3_financial_report.pdf")

    # PDF 2: Product roadmap
    doc2 = SimpleDocTemplate(str(OUT / "product_roadmap_2026.pdf"), pagesize=letter)
    elements2 = []
    elements2.append(Paragraph("Product Roadmap 2026", styles["Title"]))
    elements2.append(Spacer(1, 0.3 * inch))
    for quarter, items in [
        ("Q1 2026", ["Multimodal search MVP", "Enterprise SSO integration", "API rate limiting overhaul"]),
        ("Q2 2026", ["Video indexing pipeline", "Custom embedding fine-tuning", "SOC 2 compliance"]),
        ("Q3 2026", ["Real-time collaborative search", "On-premise deployment option", "Mobile app beta"]),
        ("Q4 2026", ["AI-powered search suggestions", "Cross-workspace federation", "General availability of mobile"]),
    ]:
        elements2.append(Paragraph(quarter, styles["Heading2"]))
        for item in items:
            elements2.append(Paragraph(f"&bull; {item}", styles["BodyText"]))
        elements2.append(Spacer(1, 0.15 * inch))
    doc2.build(elements2)
    print("  Created product_roadmap_2026.pdf")


# ── Videos (ffmpeg) ───────────────────────────────────────────────

def make_videos():
    # Video 1: Simulated dashboard with scrolling text
    subprocess.run([
        "ffmpeg", "-y", "-f", "lavfi", "-i",
        "color=c=0x1a1a2e:s=640x360:d=8,drawtext="
        "fontsize=28:fontcolor=white:x=(w-text_w)/2:y=40:"
        "text='Revenue Dashboard Q3 2025',"
        "drawtext=fontsize=20:fontcolor=0x4ade80:x=60:y=120:"
        "text='Enterprise \\: +8%',"
        "drawtext=fontsize=20:fontcolor=0xf87171:x=60:y=160:"
        "text='SMB \\: -25%',"
        "drawtext=fontsize=18:fontcolor=0x888888:x=60:y=220:"
        "text='Total Revenue \\: $4.2M',"
        "drawtext=fontsize=14:fontcolor=0x666666:x=60:y=280:"
        "text='Churn rate increased to 4.7%%'",
        "-c:v", "libx264", "-pix_fmt", "yuv420p",
        str(OUT / "revenue_dashboard_demo.mp4"),
    ], capture_output=True)
    print("  Created revenue_dashboard_demo.mp4")

    # Video 2: Simulated deployment animation
    subprocess.run([
        "ffmpeg", "-y", "-f", "lavfi", "-i",
        "color=c=0x0d1117:s=640x360:d=6,drawtext="
        "fontsize=24:fontcolor=0x58a6ff:x=40:y=40:"
        "text='Deploying to Production',"
        "drawtext=fontsize=16:fontcolor=0x8b949e:x=40:y=90:"
        "text='kubectl apply -f deployment.yaml',"
        "drawtext=fontsize=16:fontcolor=0x3fb950:x=40:y=130:"
        "text='pod/api-gateway-7d4f Ready',"
        "drawtext=fontsize=16:fontcolor=0x3fb950:x=40:y=160:"
        "text='pod/search-service-2b1c Ready',"
        "drawtext=fontsize=16:fontcolor=0xd29922:x=40:y=200:"
        "text='pod/media-pipeline-9e3a Pending',"
        "drawtext=fontsize=14:fontcolor=0x8b949e:x=40:y=260:"
        "text='Rollout 3/4 complete'",
        "-c:v", "libx264", "-pix_fmt", "yuv420p",
        str(OUT / "k8s_deployment_recording.mp4"),
    ], capture_output=True)
    print("  Created k8s_deployment_recording.mp4")


# ── Audio (ffmpeg) ────────────────────────────────────────────────

def make_audio():
    # Audio 1: Simulated meeting with TTS-like tones (just sine waves with labels)
    # We'll use ffmpeg to generate distinct audio tones that represent different "speakers"
    subprocess.run([
        "ffmpeg", "-y", "-f", "lavfi", "-i",
        "sine=frequency=300:duration=3,volume=0.3",
        "-f", "lavfi", "-i",
        "sine=frequency=450:duration=3,volume=0.3",
        "-filter_complex",
        "[0][1]concat=n=2:v=0:a=1",
        "-metadata", "title=Q3 Revenue Discussion - Board Meeting",
        "-metadata", "artist=Board Meeting Recording",
        str(OUT / "board_meeting_q3_revenue.mp3"),
    ], capture_output=True)
    print("  Created board_meeting_q3_revenue.mp3")

    # Audio 2: Different frequency pattern
    subprocess.run([
        "ffmpeg", "-y", "-f", "lavfi", "-i",
        "sine=frequency=200:duration=2,volume=0.2",
        "-f", "lavfi", "-i",
        "sine=frequency=600:duration=2,volume=0.2",
        "-f", "lavfi", "-i",
        "sine=frequency=400:duration=2,volume=0.2",
        "-filter_complex",
        "[0][1][2]concat=n=3:v=0:a=1",
        "-metadata", "title=Product Sprint Planning - Engineering Standup",
        str(OUT / "engineering_standup_sprint.wav"),
    ], capture_output=True)
    print("  Created engineering_standup_sprint.wav")


# ── Images (Gemini API) ──────────────────────────────────────────

def make_images():
    prompts = [
        ("whiteboard_architecture.png", "A photo of a whiteboard in an office covered with a hand-drawn software architecture diagram showing microservices, databases, arrows, and labels like 'API Gateway', 'Auth Service', 'PostgreSQL', 'Redis Cache'. Messy handwriting, dry erase markers, realistic office setting."),
        ("revenue_chart_screenshot.png", "A screenshot of a business analytics dashboard showing a line chart of monthly revenue from January to September 2025. The line trends upward until June then declines sharply in July-September. Clean modern UI with dark theme, numbers visible on axes."),
        ("team_standup_photo.jpg", "A candid photo of a small tech startup team of 5 people standing around a monitor in a modern office during a morning standup meeting. Laptop screens visible, sticky notes on wall, casual dress code."),
        ("server_rack_photo.jpg", "A photo of a modern data center server rack with blinking LED lights, neatly organized cables, and rack-mounted servers. Blue and green LED indicators glowing. Professional data center environment."),
    ]

    for filename, prompt in prompts:
        try:
            response = client.models.generate_content(
                model="gemini-2.5-flash-image",
                contents=[prompt],
                config=types.GenerateContentConfig(
                    response_modalities=["IMAGE", "TEXT"],
                ),
            )
            for part in response.parts:
                if part.inline_data is not None:
                    image = part.as_image()
                    image.save(str(OUT / filename))
                    print(f"  Created {filename}")
                    break
            else:
                print(f"  WARN: No image data in response for {filename}")
        except Exception as e:
            print(f"  ERROR generating {filename}: {e}")


# ── Run all ───────────────────────────────────────────────────────

if __name__ == "__main__":
    print("Generating PDFs...")
    make_pdfs()

    print("\nGenerating videos...")
    make_videos()

    print("\nGenerating audio...")
    make_audio()

    print("\nGenerating images (via Gemini API)...")
    make_images()

    print("\nDone! Files in sample_data/:")
    for f in sorted(Path("sample_data").iterdir()):
        size = f.stat().st_size
        unit = "KB" if size > 1024 else "B"
        size_str = f"{size/1024:.1f}{unit}" if size > 1024 else f"{size}{unit}"
        print(f"  {f.name:40s} {size_str}")
