@0xb1b2c3d4e5f60719;
using Other = import "sub/other.capnp";
struct Holder {
  r @0 :Other.Remote;
  rs @1 :List(Other.Remote);
  rr @2 :List(List(Other.Remote));
  m @3 :Other.Mode;
  s @4 :Other.Svc;
  ls @5 :List(Other.Svc);
  lm @6 :List(Other.Mode);
}
interface Named { op @0 Other.Remote -> Other.Remote; }
