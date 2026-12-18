@0xf2b2c3d4e5f6071e;
struct Sh {
  union {
    none @0 :Void;
    num @1 :Int32;
    text @2 :Text;
    data @3 :Data;
    pt @4 :Pt;
    ls @5 :List(Int32);
    kind @6 :Kind;
  }
  grp :union { a @7 :Int32; p @8 :Pt; }
  other @9 :Int32;
}
struct Pt { x @0 :Int32; }
enum Kind { k0 @0; k1 @1; }
struct OnlyU { union { lit @0 :Float64; sub @1 :Pt; } }
