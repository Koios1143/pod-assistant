pragma Singleton
import QtQuick

// One motion table shared by the 3D and 2D Pod views. Whole-body transforms only,
// since the glb has no animation. Angles in degrees, lengths in view units (0..1 of view height).
QtObject {
    readonly property var table: ({
        idle:     { bobAmp: 0.03, bobHz: 0.35, tilt: 4,  swayYaw: 12, spinDps: 0,   shake: 0 },
        report:   { bobAmp: 0.04, bobHz: 0.5,  tilt: 6,  swayYaw: 18, spinDps: 0,   shake: 0 },
        thinking: { bobAmp: 0.035, bobHz: 1.1, tilt: 8,  swayYaw: 0,  spinDps: 140, shake: 0 },
        working:  { bobAmp: 0.015, bobHz: 1.6, tilt: 2,  swayYaw: 6,  spinDps: 0,   shake: 0 },
        alert:    { bobAmp: 0.02, bobHz: 0.8,  tilt: 3,  swayYaw: 0,  spinDps: 0,   shake: 0.025 }
    })

    function of(state) { return table[state] || table.idle }
}
