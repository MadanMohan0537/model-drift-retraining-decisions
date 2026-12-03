import argparse, json
from pathlib import Path
from .fixtures import month, year
from .monitor import DriftMonitor, InputHealth, alert_lead_month, calibrate_false_alarm_budget
from .followthrough import follow_through_experiment

def main() -> None:
    p=argparse.ArgumentParser(); p.add_argument("--output",type=Path,default=Path("drift-report.json")); args=p.parse_args()
    reference=month(1,"reference")
    stable_history=[month(1000+i,f"history-{i:02d}") for i in range(60)]
    alarm_budget=calibrate_false_alarm_budget(reference,stable_history)
    monitor=DriftMonitor(reference,alarm_budget=alarm_budget)
    decisions=[monitor.analyze(b) for b in year()]
    ticket_decisions=[monitor.analyze(month(900+i,f"follow-up-{i}",shift=6,error=.3)) for i in range(2)]
    report={"product":"DriftDocket","months":[{"month":d.month,"action":d.action,"mature_labels":d.mature_labels,
      "performance_drop":d.performance_drop,"estimated_cost":d.estimated_cost,
      "features":[{"name":f.feature,"psi":f.psi,"ks":f.ks} for f in d.findings]} for d in decisions],
      "alert_lead_months":alert_lead_month(decisions),
      "false_alarm_budget":{"monthly_budget":alarm_budget.monthly_budget,
        "psi_threshold":alarm_budget.psi_threshold,"ks_threshold":alarm_budget.ks_threshold,
        "calibration_draws":alarm_budget.calibration_draws,"calibration_windows":alarm_budget.calibration_windows,
        "block_size":alarm_budget.block_size,
        "calibration_alarm_rate":alarm_budget.calibration_alarm_rate},
      "tickets":[d.issue_body() for d in decisions if d.action=="OPEN_RETRAIN_TICKET"]}
    report["decision_follow_through"]=follow_through_experiment(ticket_decisions)
    fault_batch=month(77,"pipeline-fault",shift=6,error=.3)
    fault_health=InputHealth(36,{"temperature":.12},{"promotion":.08},("temperature type changed",),120)
    fault_decision=monitor.analyze(fault_batch,fault_health)
    clean_decision=monitor.analyze(fault_batch,InputHealth(2,{"temperature":.01},{"promotion":0},(),120))
    report["pipeline_triage"]={
      "fault_action":fault_decision.action,
      "clean_action":clean_decision.action,
      "ranked_findings":[{"signal":f.signal,"feature":f.feature,"observed":f.observed,"threshold":f.threshold} for f in fault_decision.pipeline_findings],
      "rows_checked":fault_decision.rows_checked,
      "performance_drop":fault_decision.performance_drop,
      "acceptance_passed":fault_decision.action=="REPAIR_DATA_PIPELINE" and clean_decision.action=="OPEN_RETRAIN_TICKET" and fault_decision.rows_checked==120,
    }
    args.output.write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps({"months":len(decisions),"tickets":len(report["tickets"]),"alert_lead_months":report["alert_lead_months"],"calibration_alarm_rate":alarm_budget.calibration_alarm_rate},indent=2))
if __name__=="__main__": main()

