"""Host-selected access-policy binding for managed Mossrail stdio sessions."""
from dataclasses import dataclass
import os
from pathlib import Path
import stat

from asset_inventory import project_root, InventoryError
from mossrail_access_policy import AccessPolicy, AccessPolicyError, epoch, identifier, valid_key, verify_approval
from mossrail_document import Fault, decode

MAX_POLICY_BYTES = 128 * 1024


def _read_owned(path, workspace, limit, private=False):
    # The caller starting the trusted process chooses a policy outside project
    # files. A request/scene cannot set these launch parameters.
    try:
        p=Path(path)
        if not p.is_absolute() or '..' in p.parts or p.resolve(strict=True).is_relative_to(workspace):
            raise ValueError("policy location")
        flags=os.O_RDONLY|os.O_CLOEXEC|os.O_NONBLOCK|os.O_NOFOLLOW
        with project_root(p.parent) as parent_fd:
            fd=os.open(p.name,flags,dir_fd=parent_fd)
        try:
            info=os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.geteuid() or info.st_nlink!=1 or info.st_mode & (0o077 if private else 0o022) or info.st_size>limit:
                raise ValueError("policy file")
            body=bytearray()
            while len(body)<=limit:
                b=os.read(fd,min(16384,limit+1-len(body)))
                if not b: break
                body.extend(b)
            end=os.fstat(fd)
            if len(body)!=info.st_size or (info.st_size,info.st_mtime_ns,info.st_ctime_ns)!=(end.st_size,end.st_mtime_ns,end.st_ctime_ns):
                raise ValueError("policy changed")
        finally:
            os.close(fd)
        return bytes(body)
    except (ValueError,OSError,Fault,InventoryError) as exc:
        raise Fault("MR_POLICY_APPROVAL" if private else "MR_POLICY_FILE",
                    "Expected a stable, owned " + ("private approval key" if private else "managed policy")
                    + " file outside the project.") from exc


@dataclass(frozen=True)
class ManagedSession:
    policy: AccessPolicy
    project: str
    actor: str
    workspace: Path
    approval_inbox: str | None = None
    approval_key: str | None = None

    @classmethod
    def open(cls, path, workspace_path, project, actor, approval_inbox=None, approval_key=None):
        if not identifier(project) or not identifier(actor):
            raise Fault("MR_POLICY_SUBJECT","Set a trusted project ID and session actor.")
        workspace=Path(workspace_path).resolve(strict=True)
        try:
            source=AccessPolicy.from_document(decode(_read_owned(path,workspace,MAX_POLICY_BYTES)))
        except AccessPolicyError as exc:
            raise Fault(exc.code,str(exc)) from exc
        if (approval_inbox is None) != (approval_key is None):
            raise Fault("MR_POLICY_APPROVAL","Provide both host approval inbox and approval key.")
        if approval_inbox is not None:
            try:
                for value in (approval_inbox, approval_key):
                    p=Path(value)
                    real=p.resolve(strict=True)
                    if not p.is_absolute() or '..' in p.parts or real.is_relative_to(workspace):
                        raise ValueError("untrusted path")
            except (OSError, ValueError, RuntimeError) as exc:
                raise Fault("MR_POLICY_APPROVAL","Approval inputs must exist outside the workspace.") from exc
        return cls(source,project,actor,workspace,approval_inbox,approval_key)

    def methods(self):
        return self.policy.tools_for(self.project,self.actor)

    def authorize(self,method,args,write_session):
        actionable=dict(args)
        if method in {"scene.apply","scene.revert"} and "actor" not in actionable:
            actionable["actor"]=self.actor
        subject={"project":self.project,"actor":self.actor,"write_session":write_session}
        try:
            intent=self.policy.grant(method,actionable,**subject)
            if not (intent.writes and intent.destructive):
                return actionable,None
            if self.approval_inbox is None:
                raise AccessPolicyError("MR_POLICY_APPROVAL","No one-time approval inbox is configured.")
            from mossrail_approval_inbox import ApprovalInbox, InboxError
            key=_read_owned(self.approval_key,self.workspace,128,private=True)
            if not valid_key(key):
                raise AccessPolicyError("MR_POLICY_APPROVAL","Expected a 32 to 128 byte raw approval key.")
            inbox_path=Path(self.approval_inbox)
            if inbox_path.resolve(strict=True).is_relative_to(self.workspace):
                raise AccessPolicyError("MR_POLICY_APPROVAL","Approval inbox must remain outside the project.")
            try:
                with ApprovalInbox(inbox_path) as inbox:
                    entry=inbox.lookup(self.project,self.actor,method,actionable)
                    original=entry.receipt if entry is not None else None
                    verify_approval(original,key=key,project=self.project,actor=self.actor,
                                    method=method,params=actionable,now=epoch(None))
            except InboxError as exc:
                raise Fault("MR_POLICY_APPROVAL","Cannot read the trusted approval inbox.") from exc
        except AccessPolicyError as exc:
            raise Fault(exc.code,str(exc)) from exc
        except (OSError, RuntimeError) as exc:
            raise Fault("MR_POLICY_APPROVAL","Cannot read the trusted approval inbox.") from exc

        def consume_before_commit():
            # Called only under the scene lock, after exact revision and
            # candidate validation. One-time approval is spent before mutation.
            try:
                if inbox_path.resolve(strict=True).is_relative_to(self.workspace):
                    raise AccessPolicyError("MR_POLICY_APPROVAL","Approval inbox must remain outside the project.")
                with ApprovalInbox(inbox_path) as inbox:
                    entry=inbox.lookup(self.project,self.actor,method,actionable)
                    if entry is None or entry.receipt!=original:
                        raise AccessPolicyError("MR_POLICY_APPROVAL","The approved receipt was removed or replaced.")
                    self.policy.authorize(method,actionable,**subject,receipt=entry.receipt,
                                          approval_key=key,consume=entry.consume)
            except AccessPolicyError as exc:
                raise Fault(exc.code,str(exc)) from exc
            except (InboxError, OSError, RuntimeError) as exc:
                raise Fault("MR_POLICY_APPROVAL","Cannot consume the trusted approval receipt.") from exc
        return actionable,consume_before_commit
