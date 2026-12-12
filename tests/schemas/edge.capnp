@0xe1b2c3d4e5f6071c;

struct Weird {
  float @0 :Float64;
  str @1 :Text;
  list @2 :List(Int32);
  class @3 :Text;
  schema @4 :Text;
  type @5 :Void;
  grp :union { a @6 :Int32; b @7 :Text; }
  union { x @8 :Int32; y @9 :Text; }
  items @10 :List(Weird);
  nums @11 :List(Float32);
  texts @12 :List(Text);
}

interface Weirder {
  import @0 (from :Text, float :Float64) -> (class :Int32);
  bytes @1 (str :Text) -> (list :List(Text));
  empty @2 ();
  ints @3 (xs :List(Int64)) -> (ys :List(Int64), count :UInt32);
}

interface Left { l @0 () -> (x :Int32); }
interface Right { r @0 () -> (y :Int32); }
interface Both extends(Left, Right) { b @0 () -> (); }
interface Child extends(Both) { c @0 (arg :Left) -> (out :Left); }

struct Holder2 {
  interface Inner { deep @0 (s :Text) -> (n :Int32); }
  z @0 :Inner;
}

struct Box(T) { v @0 :T; }
struct UsesBox { b @0 :Box(Text); n @1 :Int32; }
interface Gen(T) { get @0 () -> (v :T); }
interface UsesGen { g @0 () -> (gen :Gen(Text)); }
