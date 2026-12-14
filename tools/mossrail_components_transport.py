"""Local IPC framing for a declared game peer; no listener or external networking."""
import socket
from mossrail_components_common import canonical,require
from mossrail_document import Fault,decode

LIMIT=64*1024
def exchange(frame):
    raw=canonical(frame)
    require(0<len(raw)<=LIMIT,'Peer frame exceeds local transport budget.','MR_COMPONENT_TRANSPORT')
    try:
        send,receive=socket.socketpair(socket.AF_UNIX,socket.SOCK_STREAM)
        with send, receive:
            send.settimeout(.2);receive.settimeout(.2)
            send.sendall(len(raw).to_bytes(4,'big')+raw)
            send.shutdown(socket.SHUT_WR)
            def take(count):
                chunks=bytearray()
                while len(chunks)<count:
                    part=receive.recv(count-len(chunks))
                    if not part: raise Fault('MR_COMPONENT_TRANSPORT','Truncated local peer frame.')
                    chunks+=part
                return bytes(chunks)
            length=int.from_bytes(take(4),'big')
            require(0<length<=LIMIT,'Invalid peer frame byte count.','MR_COMPONENT_TRANSPORT')
            got=take(length)
            require(not receive.recv(1) and got==raw,'Peer transport delivered invalid bytes.','MR_COMPONENT_TRANSPORT')
            return decode(got),len(got)
    except OSError:
        raise Fault('MR_COMPONENT_TRANSPORT','Local peer socket unavailable or timed out.') from None
