// LEO-PD-01 wire comb. Review dimensions in mm. X east, Y north.
// Clamp the loom to the chassis above this insulating separator.
// 1 is northwest. Feed each insulated wire before stripping its tail.
difference() {
    translate([-3.5,-7,4]) cube([7,14,4]);
    for (x=[-1.27,1.27], y=[-5.08:2.54:5.08])
        translate([x,y,3]) cylinder(d=1.9,h=6,$fn=48);
    translate([-3.5,7,6]) rotate([0,0,45]) cube([2,2,6],center=true);
}
