import QtQuick

// The weather card (panel kind "weather", protocol.WeatherFigure, #311): now on top — a large icon, the temperature,
// what it feels like and the humidity — then up to seven days (#312) as columns of day, date, icon, range and chance
// of rain; today's column is marked. Numbers in the mono face like the chart card; rain of 50% or more in the accent.
Item {
    id: root
    property var weather: null

    // Now
    Row {
        id: now
        anchors { left: parent.left; top: parent.top }
        spacing: 16
        WeatherIcon { width: 76; height: 76; kind: root.weather ? root.weather.now.icon : "cloud"; stroke: 3 }
        Column {
            anchors.verticalCenter: parent.verticalCenter
            spacing: 2
            Row {
                spacing: 10
                Text {
                    text: root.weather ? root.weather.now.temp + "°" : ""
                    color: Theme.selInk; font.family: Theme.mono; font.pixelSize: 38
                }
                Text {
                    anchors.baseline: parent.children[0].baseline
                    text: root.weather ? root.weather.now.desc : ""
                    color: Theme.ink; font.family: Theme.face; font.pixelSize: 17
                }
            }
            Text {
                text: root.weather ? "體感 " + root.weather.now.feels + "°　濕度 " + root.weather.now.humidity + "%　降雨 " + root.weather.now.rain + "%" : ""
                color: Theme.muted; font.family: Theme.face; font.pixelSize: 13; font.letterSpacing: 1
            }
        }
    }

    Rectangle { id: rule; anchors { left: parent.left; right: parent.right; top: now.bottom; topMargin: 12 } height: 1; color: Theme.rail; opacity: 0.6 }

    // Three days
    Row {
        id: days
        anchors { left: parent.left; right: parent.right; top: rule.bottom; topMargin: 10 }
        Repeater {
            model: root.weather ? root.weather.days : []
            delegate: Column {
                required property var modelData
                required property int index
                width: days.width / Math.max(3, root.weather.days.length)
                spacing: 4
                Text {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: modelData.label.replace("星期", "週")
                    color: index === 0 ? Theme.accent : Theme.ink; font.family: Theme.face; font.pixelSize: 13; font.letterSpacing: 1
                }
                Text {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: modelData.date
                    color: Theme.muted; font.family: Theme.mono; font.pixelSize: 12
                }
                WeatherIcon { anchors.horizontalCenter: parent.horizontalCenter; width: 40; height: 40; kind: modelData.icon }
                Text {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: modelData.min + "–" + modelData.max + "°"
                    color: Theme.selInk; font.family: Theme.mono; font.pixelSize: 14
                }
                Text {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: "降雨 " + modelData.rain + "%"
                    color: modelData.rain >= 50 ? Theme.accent : Theme.muted
                    font.family: Theme.face; font.pixelSize: 13
                }
            }
        }
    }

    Text {
        anchors { left: parent.left; bottom: parent.bottom }
        text: root.weather ? (root.weather.note ? root.weather.note + "　" : "") + "資料：" + root.weather.source : ""
        color: Theme.rail; font.family: Theme.face; font.pixelSize: 11
    }
}
