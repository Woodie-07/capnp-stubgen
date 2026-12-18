@0xf3b2c3d4e5f6071f;
struct OptionalDeviceConfig {
    running :union {
        none @0 :Void;
        val @1 :Bool;
    }
    deviceId :union {
        none @2 :Void;
        val @3 :Text;
    }
}
