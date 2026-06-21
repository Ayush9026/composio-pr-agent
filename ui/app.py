import os
import sys
import time
import json
from flask import Flask, render_template, jsonify, request

# Determine project root (one level up from this file)
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, PROJECT_ROOT)

app = Flask(
    __name__,
    static_folder=os.path.join(os.path.dirname(__file__), "static"),
    template_folder=os.path.join(os.path.dirname(__file__), "templates"),
)

def check_config():
    missing = []
    # Force reload environment variables in case they were set after starting Flask
    from dotenv import load_dotenv
    load_dotenv(override=True)
    
    comp_key = os.getenv("COMPOSIO_API_KEY")
    gem_key = os.getenv("GEMINI_API_KEY")
    slack_chan = os.getenv("SLACK_CHANNEL")
    
    if not comp_key or comp_key.strip() in ["", "your_composio_api_key_here"]:
        missing.append("COMPOSIO_API_KEY")
    if not gem_key or gem_key.strip() in ["", "your_gemini_api_key_here"]:
        missing.append("GEMINI_API_KEY")
    if not slack_chan or slack_chan.strip() in ["", "your_slack_channel_id_or_name_here"]:
        missing.append("SLACK_CHANNEL")
    return missing

@app.route("/")
def index():
    missing = check_config()
    config_valid = len(missing) == 0
    
    reports_path = os.path.join(PROJECT_ROOT, "reports.json")
    reports = []
    if os.path.exists(reports_path):
        try:
            with open(reports_path, "r", encoding="utf-8") as f:
                reports = json.load(f)
                if not isinstance(reports, list):
                    reports = []
        except Exception:
            pass
            
    return render_template(
        "index.html", 
        config_valid=config_valid, 
        missing_env_vars=missing,
        initial_reports=reports
    )

@app.route("/api/status")
def status():
    missing = check_config()
    config_valid = len(missing) == 0
    
    listener_active = False
    heartbeat_path = os.path.join(PROJECT_ROOT, "listener_heartbeat.txt")
    if os.path.exists(heartbeat_path):
        try:
            with open(heartbeat_path, "r") as f:
                last_heartbeat = float(f.read().strip())
            # Check if active within the last 15 seconds
            if time.time() - last_heartbeat < 15:
                listener_active = True
        except Exception:
            pass
            
    return jsonify({
        "listener_active": listener_active,
        "config_valid": config_valid,
        "missing_env_vars": missing,
        "slack_channel": os.getenv("SLACK_CHANNEL", "Not Configured")
    })

@app.route("/api/reports")
def get_reports():
    reports_path = os.path.join(PROJECT_ROOT, "reports.json")
    reports = []
    if os.path.exists(reports_path):
        try:
            with open(reports_path, "r", encoding="utf-8") as f:
                reports = json.load(f)
                if not isinstance(reports, list):
                    reports = []
        except Exception:
            pass
    return jsonify(reports)

@app.route("/api/simulate", methods=["POST"])
def simulate():
    missing = check_config()
    if missing:
        return jsonify({
            "success": False, 
            "error": f"Configuration is invalid. Missing variables: {', '.join(missing)}"
        }), 400
        
    try:
        from main import run_local_test
        # Execute the mock test run synchronously
        run_local_test()
        
        # Read the newly added report from reports.json
        reports_path = os.path.join(PROJECT_ROOT, "reports.json")
        if os.path.exists(reports_path):
            with open(reports_path, "r", encoding="utf-8") as f:
                reports = json.load(f)
                if reports and isinstance(reports, list):
                    return jsonify({"success": True, "report": reports[0]})
        return jsonify({"success": False, "error": "No report was generated in history."})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
