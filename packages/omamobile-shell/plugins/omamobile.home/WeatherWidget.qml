// SPDX-License-Identifier: MIT
import QtQuick
import Quickshell
import qs.Commons
import qs.Commons as Commons
import "HomeModel.js" as HomeModel

// Current weather from Open-Meteo (open-meteo.com: free, no key, no
// account). Off until the user turns it on in the widget's settings; then it
// asks for the forecast every 30 minutes, for the phone's own position
// (GeoClue through GeoLocation.qml, "Use my location", on by default) or the
// place the user named, sending only coordinates rounded to about 1 km.
// Nothing else leaves the phone, and with the widget off it makes no request
// at all and doesn't ask for the position either.
Item {
  id: widget

  property var home: null
  property var entry: null
  property bool editing: false
  // Someone can see it (set by Home.qml): its timers wait while not.
  property bool shown: true
  readonly property var config: entry && entry.config ? entry.config : ({})
  readonly property bool hasPlace: typeof config.latitude === "number" && typeof config.longitude === "number"
  readonly property bool useLocation: config.useLocation !== false
  readonly property bool configured: config.enabled === true && (useLocation || hasPlace)

  GeoLocation { id: geo; active: widget.shown && widget.configured && widget.useLocation }
  // Where the forecast is for: here, when the position is known; else the
  // named place; else nowhere yet.
  readonly property bool here: useLocation && !!geo.fix
  readonly property var coords: here ? { latitude: geo.fix.lat, longitude: geo.fix.lon }
    : hasPlace ? { latitude: config.latitude, longitude: config.longitude } : null

  readonly property color fg: home ? home.foreground : "white"
  readonly property color dim: home ? home.dimForeground : "white"

  // The last answer survives the widget being rebuilt (every layout edit
  // does that), so an edit is not a new request.
  // It is kept with the place it is for and the time it came: a reading for
  // another place, or one over 3 hours old, is not shown as the weather.
  property var reading: home && entry ? home.widgetCache(entry.id) : null
  property real now: Date.now()
  readonly property var forecast: HomeModel.weatherShown(reading, requestKey, now)
  readonly property string age: HomeModel.weatherAgeText(reading, requestKey, now)
  property string failure: ""
  readonly property string requestKey: configured && coords ? [coords.latitude, coords.longitude, config.units].join(",") : ""

  function refresh(force) {
    now = Date.now()
    if (!configured || !coords) return
    var c = home ? home.widgetCache(entry.id) : null
    if (!force && HomeModel.weatherFresh(c, requestKey, now)) { reading = c; return }
    var key = requestKey
    var xhr = new XMLHttpRequest()
    xhr.onreadystatechange = function() {
      if (xhr.readyState !== XMLHttpRequest.DONE) return
      // The place or unit changed meanwhile: that has its own request.
      if (key !== widget.requestKey) return
      var parsed = xhr.status === 200 ? HomeModel.parseForecast(xhr.responseText) : null
      if (!parsed) { widget.failure = "Weather unavailable"; return }
      widget.failure = ""
      widget.now = Date.now()
      widget.reading = { key: key, at: widget.now, data: parsed }
      if (widget.home) widget.home.setWidgetCache(widget.entry.id, widget.reading)
    }
    xhr.open("GET", HomeModel.forecastUrl(coords.latitude, coords.longitude, config.units))
    xhr.send()
  }

  onRequestKeyChanged: { failure = ""; refresh(false) }
  Component.onCompleted: refresh(false)

  Timer {
    interval: 30 * 60 * 1000
    repeat: true
    running: widget.configured && widget.shown
    onTriggered: widget.refresh(true)
  }
  // The reading ages also when no answer comes.
  Timer {
    interval: 60 * 1000
    repeat: true
    running: widget.configured && widget.shown && !!widget.reading
    onTriggered: {
      widget.now = Date.now()
      // The clock moved: the reading's age is unknown or too high and nothing
      // else is said. Ask again, once (without a reading this timer stops).
      if (widget.reading.key === widget.requestKey && !widget.forecast && !widget.failure) {
        widget.reading = null
        widget.refresh(false)
      }
    }
  }
  // Shown again: refresh() asks only when the cached answer is 30 minutes old.
  onShownChanged: if (shown) refresh(false)

  readonly property var look: forecast ? HomeModel.weatherText(forecast.code) : ({ icon: "󰖐", text: "" })
  readonly property string unit: config.units === "fahrenheit" ? "°F" : "°C"

  // Not set up: say what it would do and open the settings.
  Column {
    anchors.centerIn: parent
    width: widget.width - Style.spacing.xxl * 2
    visible: !widget.configured
    spacing: Style.spacing.xs

    Text {
      width: parent.width
      horizontalAlignment: Text.AlignHCenter
      textFormat: Text.PlainText
      text: "󰖐  Weather is off"
      color: widget.fg
      font.family: Style.font.family
      font.pixelSize: Style.font.title
    }
    Text {
      width: parent.width
      visible: widget.height > 90
      horizontalAlignment: Text.AlignHCenter
      textFormat: Text.PlainText
      text: "Tap to turn it on. Uses open-meteo.com."
      color: widget.dim
      font.family: Style.font.family
      font.pixelSize: Style.font.body
      wrapMode: Text.Wrap
    }
  }

  Row {
    anchors.centerIn: parent
    visible: widget.configured
    spacing: Style.spacing.xl

    Text {
      anchors.verticalCenter: parent.verticalCenter
      textFormat: Text.PlainText
      text: widget.look.icon
      color: Commons.Color.accent
      font.family: Style.font.family
      font.pixelSize: Math.min(widget.height * 0.55, Style.font.displayLarge * 1.6)
    }

    Column {
      anchors.verticalCenter: parent.verticalCenter
      spacing: Style.spacing.xxs

      Text {
        textFormat: Text.PlainText
        text: widget.forecast ? widget.forecast.temperature + widget.unit
          : widget.failure || (!widget.coords && geo.failure ? geo.failure + ". Tap to name a place."
            : !widget.coords ? "Finding your location…" : "…")
        color: widget.fg
        font.family: Style.font.family
        font.pixelSize: widget.forecast ? Style.font.displayLarge : Style.font.body
      }
      Text {
        textFormat: Text.PlainText
        visible: !!widget.forecast
        text: widget.forecast ? [widget.age, widget.here ? "Your location" : widget.config.place, widget.look.text,
          widget.forecast.high !== null ? "↑" + widget.forecast.high + "° ↓" + widget.forecast.low + "°" : ""]
          .filter(function(s) { return !!s }).join(" · ") : ""
        color: widget.dim
        font.family: Style.font.family
        font.pixelSize: Style.font.body
        elide: Text.ElideRight
        width: Math.min(implicitWidth, widget.width - Style.space(90))
      }
    }
  }

  MouseArea {
    anchors.fill: parent
    enabled: !widget.editing
    onClicked: {
      if ((!widget.configured || !widget.coords) && widget.home) widget.home.openSettings(widget.entry.id)
      else widget.refresh(true)
    }
  }
}
