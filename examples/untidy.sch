<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE eagle SYSTEM "eagle.dtd">
<eagle version="7.1.0">
<drawing>
<settings><setting alwaysvectorfont="no" /><setting verticaltext="up" /></settings>
<grid distance="0.1" unitdist="inch" unit="inch" style="lines" multiple="1" display="no" altdistance="0.01" altunitdist="inch" altunit="inch" />
<layers>
<layer number="91" name="Nets" color="2" fill="1" visible="yes" active="yes" />
<layer number="92" name="Busses" color="1" fill="1" visible="yes" active="yes" />
<layer number="93" name="Pins" color="2" fill="1" visible="no" active="yes" />
<layer number="94" name="Symbols" color="4" fill="1" visible="yes" active="yes" />
<layer number="95" name="Names" color="7" fill="1" visible="yes" active="yes" />
<layer number="96" name="Values" color="7" fill="1" visible="yes" active="yes" />
<layer number="97" name="Info" color="7" fill="1" visible="yes" active="yes" />
<layer number="98" name="Guide" color="6" fill="1" visible="yes" active="yes" />
</layers>
<schematic xreflabel="%F%N/%S.%C%R" xrefpart="/%S.%C%R">
<description>A light that blinks. Example for schtidy; every symbol was drawn for it.</description>
<libraries>
<library name="demo">
<packages />
<symbols>
<symbol name="R"><wire x1="-2.54" y1="-0.889" x2="2.54" y2="-0.889" width="0.254" layer="94" /><wire x1="2.54" y1="-0.889" x2="2.54" y2="0.889" width="0.254" layer="94" /><wire x1="2.54" y1="0.889" x2="-2.54" y2="0.889" width="0.254" layer="94" /><wire x1="-2.54" y1="0.889" x2="-2.54" y2="-0.889" width="0.254" layer="94" /><text x="-2.54" y="1.524" size="1.778" layer="95">&gt;NAME</text><text x="-2.54" y="-3.302" size="1.778" layer="96">&gt;VALUE</text><pin name="1" x="-5.08" y="0" visible="off" length="short" direction="pas" /><pin name="2" x="5.08" y="0" visible="off" length="short" direction="pas" rot="R180" /></symbol>
<symbol name="GND"><wire x1="-1.905" y1="0" x2="1.905" y2="0" width="0.254" layer="94" /><text x="-2.54" y="-2.54" size="1.778" layer="96">&gt;VALUE</text><pin name="GND" x="0" y="2.54" visible="off" length="short" direction="sup" rot="R270" /></symbol>
<symbol name="VCC"><wire x1="-1.27" y1="-1.27" x2="0" y2="0" width="0.254" layer="94" /><wire x1="0" y1="0" x2="1.27" y2="-1.27" width="0.254" layer="94" /><text x="-2.54" y="1.27" size="1.778" layer="96">&gt;VALUE</text><pin name="VCC" x="0" y="-2.54" visible="off" length="short" direction="sup" rot="R90" /></symbol>
<symbol name="C"><rectangle x1="-2.032" y1="0.381" x2="2.032" y2="0.889" layer="94" /><rectangle x1="-2.032" y1="-0.889" x2="2.032" y2="-0.381" layer="94" /><wire x1="0" y1="2.54" x2="0" y2="0.889" width="0.1524" layer="94" /><wire x1="0" y1="-0.889" x2="0" y2="-2.54" width="0.1524" layer="94" /><text x="2.54" y="0.762" size="1.778" layer="95">&gt;NAME</text><text x="2.54" y="-2.54" size="1.778" layer="96">&gt;VALUE</text><pin name="1" x="0" y="5.08" visible="off" length="short" direction="pas" rot="R270" /><pin name="2" x="0" y="-5.08" visible="off" length="short" direction="pas" rot="R90" /></symbol>
<symbol name="LED"><wire x1="-1.27" y1="1.27" x2="1.27" y2="1.27" width="0.254" layer="94" /><wire x1="1.27" y1="1.27" x2="0" y2="-1.27" width="0.254" layer="94" /><wire x1="0" y1="-1.27" x2="-1.27" y2="1.27" width="0.254" layer="94" /><wire x1="-1.27" y1="-1.27" x2="1.27" y2="-1.27" width="0.254" layer="94" /><wire x1="0" y1="2.54" x2="0" y2="1.27" width="0.1524" layer="94" /><wire x1="0" y1="-1.27" x2="0" y2="-2.54" width="0.1524" layer="94" /><wire x1="-2.032" y1="0.254" x2="-3.302" y2="-1.016" width="0.1524" layer="94" /><wire x1="-2.032" y1="-1.016" x2="-3.302" y2="-2.286" width="0.1524" layer="94" /><text x="2.54" y="0.762" size="1.778" layer="95">&gt;NAME</text><text x="2.54" y="-2.54" size="1.778" layer="96">&gt;VALUE</text><pin name="A" x="0" y="5.08" visible="off" length="short" direction="pas" rot="R270" /><pin name="K" x="0" y="-5.08" visible="off" length="short" direction="pas" rot="R90" /></symbol>
<symbol name="TIMER"><wire x1="-10.16" y1="-12.7" x2="12.7" y2="-12.7" width="0.254" layer="94" /><wire x1="12.7" y1="-12.7" x2="12.7" y2="12.7" width="0.254" layer="94" /><wire x1="12.7" y1="12.7" x2="-10.16" y2="12.7" width="0.254" layer="94" /><wire x1="-10.16" y1="12.7" x2="-10.16" y2="-12.7" width="0.254" layer="94" /><text x="5.08" y="14.224" size="1.778" layer="95">&gt;NAME</text><text x="5.08" y="-16.002" size="1.778" layer="96">&gt;VALUE</text><pin name="DIS" x="-15.24" y="7.62" length="middle" direction="oc" /><pin name="THR" x="-15.24" y="-2.54" length="middle" direction="in" /><pin name="TRG" x="-15.24" y="-7.62" length="middle" direction="in" /><pin name="OUT" x="17.78" y="7.62" length="middle" direction="out" rot="R180" /><pin name="CTL" x="17.78" y="-7.62" length="middle" direction="pas" rot="R180" /><pin name="VCC" x="-2.54" y="17.78" length="middle" direction="pwr" rot="R270" /><pin name="RST" x="2.54" y="17.78" length="middle" direction="in" rot="R270" /><pin name="GND" x="0" y="-17.78" length="middle" direction="pwr" rot="R90" /></symbol>
<symbol name="PLUG"><wire x1="-5.08" y1="-5.08" x2="0" y2="-5.08" width="0.254" layer="94" /><wire x1="0" y1="-5.08" x2="0" y2="5.08" width="0.254" layer="94" /><wire x1="0" y1="5.08" x2="-5.08" y2="5.08" width="0.254" layer="94" /><wire x1="-5.08" y1="5.08" x2="-5.08" y2="-5.08" width="0.254" layer="94" /><text x="-5.08" y="6.35" size="1.778" layer="95">&gt;NAME</text><text x="-5.08" y="-7.62" size="1.778" layer="96">&gt;VALUE</text><pin name="+" x="5.08" y="2.54" length="middle" direction="pas" rot="R180" /><pin name="-" x="5.08" y="-2.54" length="middle" direction="pas" rot="R180" /></symbol>
</symbols>
<devicesets>
<deviceset name="R"><gates><gate name="G$1" symbol="R" x="0" y="0" /></gates><devices><device name=""><technologies><technology name="" /></technologies></device></devices></deviceset>
<deviceset name="GND"><gates><gate name="G$1" symbol="GND" x="0" y="0" /></gates><devices><device name=""><technologies><technology name="" /></technologies></device></devices></deviceset>
<deviceset name="VCC"><gates><gate name="G$1" symbol="VCC" x="0" y="0" /></gates><devices><device name=""><technologies><technology name="" /></technologies></device></devices></deviceset>
<deviceset name="C"><gates><gate name="G$1" symbol="C" x="0" y="0" /></gates><devices><device name=""><technologies><technology name="" /></technologies></device></devices></deviceset>
<deviceset name="LED"><gates><gate name="G$1" symbol="LED" x="0" y="0" /></gates><devices><device name=""><technologies><technology name="" /></technologies></device></devices></deviceset>
<deviceset name="TIMER"><gates><gate name="G$1" symbol="TIMER" x="0" y="0" /></gates><devices><device name=""><technologies><technology name="" /></technologies></device></devices></deviceset>
<deviceset name="PLUG"><gates><gate name="G$1" symbol="PLUG" x="0" y="0" /></gates><devices><device name=""><technologies><technology name="" /></technologies></device></devices></deviceset>
</devicesets>
</library>
</libraries>
<attributes />
<variantdefs />
<classes><class number="0" name="default" width="0" drill="0" /></classes>
<parts>
<part name="J1" library="demo" deviceset="PLUG" device="" value="5 V" />
<part name="C1" library="demo" deviceset="C" device="" value="10u" />
<part name="C2" library="demo" deviceset="C" device="" value="100n" />
<part name="R1" library="demo" deviceset="R" device="" value="10k" />
<part name="R2" library="demo" deviceset="R" device="" value="68k" />
<part name="C3" library="demo" deviceset="C" device="" value="10u" />
<part name="U1" library="demo" deviceset="TIMER" device="" value="timer" />
<part name="C4" library="demo" deviceset="C" device="" value="10n" />
<part name="R3" library="demo" deviceset="R" device="" value="1k" />
<part name="D1" library="demo" deviceset="LED" device="" value="red" />
<part name="V1" library="demo" deviceset="VCC" device="" value="VCC" />
<part name="G1" library="demo" deviceset="GND" device="" value="GND" />
</parts>
<sheets>
<sheet>
<plain />
<instances>
<instance part="J1" gate="G$1" x="-83.82" y="-20.32" />
<instance part="C1" gate="G$1" x="-17.78" y="43.18" />
<instance part="C2" gate="G$1" x="45.72" y="27.94" />
<instance part="R1" gate="G$1" x="-53.34" y="22.86" />
<instance part="R2" gate="G$1" x="-48.26" y="-10.16" rot="R90" />
<instance part="C3" gate="G$1" x="-27.94" y="-27.94" />
<instance part="U1" gate="G$1" x="0" y="0" />
<instance part="C4" gate="G$1" x="58.42" y="-5.08" />
<instance part="R3" gate="G$1" x="40.64" y="-25.4" />
<instance part="D1" gate="G$1" x="20.32" y="-38.1" />
<instance part="V1" gate="G$1" x="-66.04" y="45.72" />
<instance part="G1" gate="G$1" x="-10.16" y="-45.72" />
</instances>
<busses />
<nets>
<net name="VCC" class="0"><segment><pinref part="J1" gate="G$1" pin="+" /><pinref part="C1" gate="G$1" pin="1" /><pinref part="C2" gate="G$1" pin="1" /><pinref part="R1" gate="G$1" pin="1" /><pinref part="U1" gate="G$1" pin="VCC" /><pinref part="U1" gate="G$1" pin="RST" /><pinref part="V1" gate="G$1" pin="VCC" /><wire width="0.1524" layer="91" x1="-78.74" y1="-17.78" x2="-58.42" y2="-17.78" /><wire width="0.1524" layer="91" x1="-66.04" y1="43.18" x2="-58.42" y2="43.18" /><wire width="0.1524" layer="91" x1="-58.42" y1="43.18" x2="-21.59" y2="43.18" /><wire width="0.1524" layer="91" x1="-21.59" y1="48.26" x2="-17.78" y2="48.26" /><wire width="0.1524" layer="91" x1="-17.78" y1="48.26" x2="-2.54" y2="48.26" /><wire width="0.1524" layer="91" x1="-2.54" y1="17.78" x2="2.54" y2="17.78" /><wire width="0.1524" layer="91" x1="-2.54" y1="33.02" x2="45.72" y2="33.02" /><wire width="0.1524" layer="91" x1="-58.42" y1="-17.78" x2="-58.42" y2="22.86" /><wire width="0.1524" layer="91" x1="-58.42" y1="22.86" x2="-58.42" y2="43.18" /><wire width="0.1524" layer="91" x1="-21.59" y1="43.18" x2="-21.59" y2="48.26" /><wire width="0.1524" layer="91" x1="-2.54" y1="17.78" x2="-2.54" y2="33.02" /><wire width="0.1524" layer="91" x1="-2.54" y1="33.02" x2="-2.54" y2="48.26" /><junction x="-58.42" y="22.86" /><junction x="-58.42" y="43.18" /><junction x="-17.78" y="48.26" /><junction x="-2.54" y="17.78" /><junction x="-2.54" y="33.02" /></segment></net><net name="GND" class="0"><segment><pinref part="J1" gate="G$1" pin="-" /><pinref part="C1" gate="G$1" pin="2" /><pinref part="C2" gate="G$1" pin="2" /><pinref part="C3" gate="G$1" pin="2" /><pinref part="C4" gate="G$1" pin="2" /><pinref part="D1" gate="G$1" pin="K" /><pinref part="U1" gate="G$1" pin="GND" /><pinref part="G1" gate="G$1" pin="GND" /><wire width="0.1524" layer="91" x1="-78.74" y1="-33.02" x2="-27.94" y2="-33.02" /><wire width="0.1524" layer="91" x1="-27.94" y1="-33.02" x2="0" y2="-33.02" /><wire width="0.1524" layer="91" x1="-17.78" y1="22.86" x2="45.72" y2="22.86" /><wire width="0.1524" layer="91" x1="-10.16" y1="-43.18" x2="0" y2="-43.18" /><wire width="0.1524" layer="91" x1="0" y1="-43.18" x2="20.32" y2="-43.18" /><wire width="0.1524" layer="91" x1="20.32" y1="-43.18" x2="58.42" y2="-43.18" /><wire width="0.1524" layer="91" x1="45.72" y1="22.86" x2="62.23" y2="22.86" /><wire width="0.1524" layer="91" x1="58.42" y1="-10.16" x2="62.23" y2="-10.16" /><wire width="0.1524" layer="91" x1="-78.74" y1="-33.02" x2="-78.74" y2="-22.86" /><wire width="0.1524" layer="91" x1="-17.78" y1="22.86" x2="-17.78" y2="38.1" /><wire width="0.1524" layer="91" x1="0" y1="-43.18" x2="0" y2="-33.02" /><wire width="0.1524" layer="91" x1="0" y1="-33.02" x2="0" y2="-17.78" /><wire width="0.1524" layer="91" x1="58.42" y1="-43.18" x2="58.42" y2="-10.16" /><wire width="0.1524" layer="91" x1="62.23" y1="-10.16" x2="62.23" y2="22.86" /><junction x="-27.94" y="-33.02" /><junction x="0" y="-43.18" /><junction x="0" y="-33.02" /><junction x="20.32" y="-43.18" /><junction x="45.72" y="22.86" /><junction x="58.42" y="-10.16" /></segment></net><net name="DIS" class="0"><segment><pinref part="R1" gate="G$1" pin="2" /><pinref part="R2" gate="G$1" pin="1" /><pinref part="U1" gate="G$1" pin="DIS" /><wire width="0.1524" layer="91" x1="-48.26" y1="-15.24" x2="-45.72" y2="-15.24" /><wire width="0.1524" layer="91" x1="-48.26" y1="22.86" x2="-45.72" y2="22.86" /><wire width="0.1524" layer="91" x1="-45.72" y1="7.62" x2="-15.24" y2="7.62" /><wire width="0.1524" layer="91" x1="-45.72" y1="-15.24" x2="-45.72" y2="7.62" /><wire width="0.1524" layer="91" x1="-45.72" y1="7.62" x2="-45.72" y2="22.86" /><junction x="-45.72" y="7.62" /></segment></net><net name="RAMP" class="0"><segment><pinref part="R2" gate="G$1" pin="2" /><pinref part="C3" gate="G$1" pin="1" /><pinref part="U1" gate="G$1" pin="THR" /><pinref part="U1" gate="G$1" pin="TRG" /><wire width="0.1524" layer="91" x1="-50.8" y1="-22.86" x2="-27.94" y2="-22.86" /><wire width="0.1524" layer="91" x1="-50.8" y1="-5.08" x2="-48.26" y2="-5.08" /><wire width="0.1524" layer="91" x1="-27.94" y1="-22.86" x2="-15.24" y2="-22.86" /><wire width="0.1524" layer="91" x1="-50.8" y1="-22.86" x2="-50.8" y2="-5.08" /><wire width="0.1524" layer="91" x1="-15.24" y1="-22.86" x2="-15.24" y2="-7.62" /><wire width="0.1524" layer="91" x1="-15.24" y1="-7.62" x2="-15.24" y2="-2.54" /><junction x="-27.94" y="-22.86" /><junction x="-15.24" y="-7.62" /></segment></net><net name="CTL" class="0"><segment><pinref part="U1" gate="G$1" pin="CTL" /><pinref part="C4" gate="G$1" pin="1" /><wire width="0.1524" layer="91" x1="17.78" y1="0" x2="58.42" y2="0" /><wire width="0.1524" layer="91" x1="17.78" y1="-7.62" x2="17.78" y2="0" /></segment></net><net name="OUT" class="0"><segment><pinref part="U1" gate="G$1" pin="OUT" /><pinref part="R3" gate="G$1" pin="1" /><wire width="0.1524" layer="91" x1="17.78" y1="7.62" x2="35.56" y2="7.62" /><wire width="0.1524" layer="91" x1="35.56" y1="-25.4" x2="35.56" y2="7.62" /></segment></net><net name="LED" class="0"><segment><pinref part="R3" gate="G$1" pin="2" /><pinref part="D1" gate="G$1" pin="A" /><wire width="0.1524" layer="91" x1="20.32" y1="-33.02" x2="45.72" y2="-33.02" /><wire width="0.1524" layer="91" x1="45.72" y1="-33.02" x2="45.72" y2="-25.4" /></segment></net></nets>
</sheet>
</sheets>
</schematic>
</drawing>
</eagle>
