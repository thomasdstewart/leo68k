// Revision C, mm. Review gauges only. Origin at header centre on PCB.
// +X east, +Y north, +Z above board. Pin 1 northwest.
// openscad -D 'part="plug"' -o plug.stl hardware/J1-guide.scad
part = "guide";
module envelope(w, d, length, rib, h) {
    translate([-w/2,-d/2,0]) cube([w,d,h]);
    translate([-rib,4.5-length/2,0]) cube([rib-2.6,length,h]);
}
if (part == "guide") {
    // Capture in chassis, aligned on header jig before wiring.
    difference() {
        translate([-3.95,-7.75,0]) cube([7.9,15.5,11.5]);
        translate([0,0,-0.1]) envelope(5.8,13.4,2.4,3.55,11.7);
    }
} else {
    assert(part == "plug");
    // Solid GO gauge for integral keyed receptacle overmould.
    envelope(5.5,13.1,2.0,3.4,10.5);
}
