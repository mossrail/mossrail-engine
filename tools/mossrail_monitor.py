"""Shared CLI view and coordination for bounded local agent sessions."""
from mossrail_document import Fault, decode, sha
from mossrail_monitor_observations import validate
from mossrail_monitor_reports import status, text
from mossrail_monitor_store import append, create, read, state


def dispatch(workspace, command, options):
    journal=options["journal"]
    session=options.get("session")
    if command=="status":
        rows=read(workspace,journal,session)
        result=status(rows if session is None else [rows],full=session is not None)
        return text(result) if options["format"]=="text" else result,0
    if command=="create":
        record=create(workspace,journal,session,options["agent"])
    elif command=="mark":
        data,_=workspace.read(options["observation"],4096)
        try:
            event=validate(decode(data))
        except Fault as exc:
            raise Fault("MR_MONITOR_SCHEMA","Expected a bounded, redacted observation only.") from exc
        record=append(workspace,journal,session,event)
    elif command=="scene":
        source=options["scene"]
        raw,_=workspace.read(source)
        revision=sha(raw)
        trace=workspace.audit(source,revision,limit=1)
        # Only the trustworthy summary, not imported text or raw journal contents.
        event={"kind":"snapshots","operation":"scene-audit","subject":"scene-sha256:"+revision,
               "status":"pending" if trace["pending"] else "observed",
               "detail":f'verified={trace["snapshots_verified"]}; gaps={trace["continuity_gap_count"]}; '
                        f'current_tip_match={trace["tip_matches"]}'}
        record=append(workspace,journal,session,event)
    elif command=="cancel":
        record=append(workspace,journal,session,{"kind":"cancel_requested"},allowed_states={"running"})
    elif command=="run":
        from mossrail_monitor_runner import run
        record=run(workspace,journal,session,options["project"],options["frames"])
        return status([record]),0 if state(record)=="finished" else 3
    else:
        raise Fault("MR_MONITOR_SCHEMA","Unsupported session command.")
    return status([record]),0
