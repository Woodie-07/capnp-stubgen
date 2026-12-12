@0xdbb9ad1f14bf0b36;

const answer :UInt32 = 42;
const greeting :Text = "hi";

enum Color { red @0; green @1; blue @2; }

struct Point {
  x @0 :Float64;
  y @1 :Float64;
  label @2 :Text;
  blob @3 :Data;
  color @4 :Color;
  tags @5 :List(Text);
  nested @6 :List(Point);
  flag @7 :Bool;
  n @8 :Int32;
  opt :union {
    none @9 :Void;
    num @10 :UInt16;
    text @11 :Text;
  }
  inner @12 :Inner;
  struct Inner { a @0 :Int8; }
  enum Kind { one @0; two @1; }
  kind @13 :Kind;
  any @14 :AnyPointer;
}

interface Value {
  read @0 () -> (value :Float64);
}

interface Base {
  ping @0 () -> ();
}

interface Calculator extends(Base) {
  evaluate @0 (expression :Expression) -> (value :Value);
  add @1 (a :Float64, b :Float64) -> (sum :Float64, note :Text);
  single @2 (a :Int32) -> (r :Int32);
  noargs @3 () -> ();
  takeCap @4 (v :Value, p :Point) -> (p2 :Point);
  struct Expression {
    union {
      literal @0 :Float64;
      previousResult @1 :Value;
    }
  }
}
