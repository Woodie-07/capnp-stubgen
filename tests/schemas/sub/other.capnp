@0xa1b2c3d4e5f60718;
struct Remote { v @0 :Int32; }
interface Svc { go @0 (r :Remote) -> (r :Remote); }
enum Mode { a @0; b @1; }
