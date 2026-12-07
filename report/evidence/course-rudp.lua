-- Display the RUDP course protocol from the experiment capture.
local rudp = Proto("course_rudp", "Course RUDP")
local kind = {[1]="DATA",[2]="ACK",[3]="SYN",[4]="SYNACK",[5]="FIN",[6]="FINACK"}
local magic = ProtoField.string("course_rudp.magic","Magic")
local ver = ProtoField.uint8("course_rudp.version","Version",base.DEC)
local typ = ProtoField.uint8("course_rudp.type","Type",base.DEC,kind)
local seq = ProtoField.uint32("course_rudp.seq","Sequence",base.DEC)
local ack = ProtoField.uint32("course_rudp.ack","Cumulative ACK",base.DEC)
local win = ProtoField.uint16("course_rudp.window","Window (segments)",base.DEC)
local len = ProtoField.uint16("course_rudp.length","Payload length",base.DEC)
local nsack = ProtoField.uint8("course_rudp.sack_count","SACK block count",base.DEC)
local sstart = ProtoField.uint32("course_rudp.sack_start","SACK start (inclusive)",base.DEC)
local send = ProtoField.uint32("course_rudp.sack_end","SACK end (exclusive)",base.DEC)
local cmd = ProtoField.string("course_rudp.command","File command")
local crc = ProtoField.uint32("course_rudp.crc","CRC32",base.HEX)
rudp.fields = {magic,ver,typ,seq,ack,win,len,nsack,sstart,send,cmd,crc}

function rudp.dissector(buffer,info,tree)
  if buffer:len()<20 or buffer(0,2):string()~="RU" then return 0 end
  local ptype, size=buffer(3,1):uint(), buffer(14,2):uint()
  if buffer:len()<20+size then return 0 end
  local section=tree:add(rudp,buffer(),"Course RUDP | 16-byte header + payload + CRC32")
  section:add(magic,buffer(0,2))
  section:add(ver,buffer(2,1))
  section:add(typ,buffer(3,1))
  section:add(seq,buffer(4,4))
  section:add(ack,buffer(8,4))
  section:add(win,buffer(12,2))
  section:add(len,buffer(14,2))
  section:add(crc,buffer(16+size,4))
  local label=string.format("%s  Seq=%u  Ack=%u  Payload=%u",kind[ptype] or "UNKNOWN",buffer(4,4):uint(),buffer(8,4):uint(),size)
  if ptype==2 and size>=1 then
    local count=buffer(16,1):uint()
    section:add(nsack,buffer(16,1))
    for i=0,count-1 do
      local at=17+i*8
      if at+8>16+size then break end
      section:add(sstart,buffer(at,4))
      section:add(send,buffer(at+4,4))
      label=label..string.format("  SACK [%u,%u)",buffer(at,4):uint(),buffer(at+4,4):uint())
    end
  elseif ptype==1 and size>0 and size<=255 then
    local contents=buffer(16,size):string()
    local request=contents:match("^([A-Z]+ [^\n]+)\n$")
    if request and (request:match("^GET ") or request:match("^RESUME ")) then
      section:add(cmd,buffer(16,size),request)
      label=label.."  "..request
    end
  end
  info.cols.protocol="RUDP"
  info.cols.info=label
  return buffer:len()
end

for port=9000,9003 do
  DissectorTable.get("udp.port"):add(port,rudp)
end

