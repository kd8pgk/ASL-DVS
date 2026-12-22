package io.github.kd8pgk.nodetalker

import android.Manifest
import android.app.Activity
import android.app.AlertDialog
import android.content.Intent
import android.content.pm.PackageManager
import android.media.AudioManager
import android.os.Build
import android.os.Bundle
import android.os.PowerManager
import android.provider.Settings
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.view.WindowInsets
import android.widget.BaseAdapter
import android.widget.Button
import android.widget.CheckBox
import android.widget.EditText
import android.widget.ListView
import android.widget.RadioButton
import android.widget.SeekBar
import android.widget.TextView
import android.widget.Toast
import java.util.UUID

class NodesActivity : Activity() {
    private lateinit var list: ListView
    private lateinit var empty: TextView
    private var nodes: List<Node> = emptyList()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_nodes)
        fitInsets(findViewById(R.id.root))
        list = findViewById(R.id.list)
        empty = findViewById(R.id.empty)
        list.adapter = adapter
        list.setOnItemClickListener { _, _, pos, _ -> open(nodes[pos]) }
        list.setOnItemLongClickListener { _, _, pos, _ -> manage(nodes[pos]); true }
        findViewById<Button>(R.id.add).setOnClickListener { edit(null) }
        findViewById<Button>(R.id.audio).setOnClickListener { audioSettings() }
        findViewById<Button>(R.id.bluetooth).setOnClickListener { bluetoothInfo() }
        findViewById<Button>(R.id.battery).setOnClickListener { batterySettings() }
        val keep = findViewById<CheckBox>(R.id.keep_on)
        keep.isChecked = NodeStore.keepScreenOn(this)
        keep.setOnCheckedChangeListener { _, on -> NodeStore.setKeepScreenOn(this, on) }
        val live = findViewById<CheckBox>(R.id.live_text)
        live.isChecked = NodeStore.liveText(this)
        live.setOnCheckedChangeListener { _, on -> NodeStore.setLiveText(this, on) }
        findViewById<TextView>(R.id.version).text = getString(R.string.app_version, BuildConfig.VERSION_NAME)
        findViewById<TextView>(R.id.license).apply {
            paintFlags = paintFlags or android.graphics.Paint.UNDERLINE_TEXT_FLAG
            setOnClickListener { openLicense() }
        }
    }

    override fun onResume() {
        super.onResume()
        refresh()
    }

    private fun openLicense() {
        try {
            startActivity(Intent(Intent.ACTION_VIEW, android.net.Uri.parse(getString(R.string.license_url))))
        } catch (e: android.content.ActivityNotFoundException) {
            Toast.makeText(this, getString(R.string.license_url), Toast.LENGTH_LONG).show()
        }
    }

    private fun batteryFree() = (getSystemService(POWER_SERVICE) as PowerManager).isIgnoringBatteryOptimizations(packageName)

    private fun batterySettings() {
        val tries = listOf(
            Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS),
            Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, android.net.Uri.parse("package:$packageName")),
        )
        for (i in tries) {
            try {
                startActivity(i)
                return
            } catch (e: android.content.ActivityNotFoundException) {
                continue
            }
        }
    }

    private fun refresh() {
        val free = batteryFree()
        findViewById<TextView>(R.id.battery_text).text = getString(if (free) R.string.battery_ok else R.string.battery_warn)
        findViewById<TextView>(R.id.battery_text).setTextColor(getColor(if (free) R.color.muted else R.color.amber))
        nodes = NodeStore.all(this)
        adapter.notifyDataSetChanged()
        list.visibility = if (nodes.isEmpty()) View.GONE else View.VISIBLE
        empty.visibility = if (nodes.isEmpty()) View.VISIBLE else View.GONE
    }

    private val adapter = object : BaseAdapter() {
        override fun getCount() = nodes.size
        override fun getItem(position: Int) = nodes[position]
        override fun getItemId(position: Int) = position.toLong()
        override fun getView(position: Int, convertView: View?, parent: ViewGroup): View {
            val v = convertView ?: LayoutInflater.from(parent.context).inflate(R.layout.row_node, parent, false)
            val n = nodes[position]
            v.findViewById<TextView>(R.id.name).text = n.title
            val away = when {
                n.awayHost.isEmpty() -> ""
                n.awayAuto -> getString(R.string.row_away_learned, n.awayText)
                else -> getString(R.string.row_away, n.awayText)
            }
            v.findViewById<TextView>(R.id.url).text = if (away.isEmpty()) n.origin else n.origin + "\n" + away
            return v
        }
    }

    private fun open(n: Node) {
        startActivity(Intent(this, TalkerActivity::class.java).putExtra(TalkerActivity.EXTRA_NODE, n.id))
    }

    private fun manage(n: Node) {
        val items = mutableListOf(getString(R.string.edit), getString(R.string.delete))
        if (n.pin.isNotEmpty() || n.lhPin.isNotEmpty()) items.add(getString(R.string.forget_cert))
        AlertDialog.Builder(this)
            .setTitle(n.title)
            .setItems(items.toTypedArray()) { _, which ->
                when (which) {
                    0 -> edit(n)
                    1 -> AlertDialog.Builder(this)
                        .setMessage(getString(R.string.delete_confirm, n.title))
                        .setPositiveButton(R.string.delete) { _, _ -> NodeStore.delete(this, n.id); refresh() }
                        .setNegativeButton(R.string.cancel, null)
                        .show()
                    2 -> {
                        NodeStore.put(this, n.copy(pin = "", lhPin = ""))
                        Toast.makeText(this, R.string.cert_forgotten, Toast.LENGTH_LONG).show()
                        refresh()
                    }
                }
            }
            .show()
    }

    private fun edit(n: Node?) {
        val v = LayoutInflater.from(this).inflate(R.layout.dialog_node, null)
        val name = v.findViewById<EditText>(R.id.name)
        val address = v.findViewById<EditText>(R.id.address)
        val port = v.findViewById<EditText>(R.id.port)
        val https = v.findViewById<CheckBox>(R.id.https)
        val away = v.findViewById<EditText>(R.id.away)
        away.setText(if (n != null && !n.awayAuto) n.awayText else "")
        name.setText(n?.name.orEmpty())
        address.setText(n?.host.orEmpty())
        port.setText(String.format(java.util.Locale.ROOT, "%d", n?.port ?: Node.DEFAULT_PORT))
        https.isChecked = n?.https ?: false
        val dlg = AlertDialog.Builder(this)
            .setTitle(if (n == null) R.string.edit_title_add else R.string.edit_title_edit)
            .setView(v)
            .setPositiveButton(R.string.save, null)
            .setNegativeButton(R.string.cancel, null)
            .create()
        dlg.setOnShowListener {
            dlg.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener {
                val (host, p, h) = Node.parseAddress(address.text.toString())
                if (!Node.validHost(host)) {
                    address.error = getString(R.string.bad_address)
                    return@setOnClickListener
                }
                val portNum = p ?: port.text.toString().trim().toIntOrNull()
                if (portNum == null || portNum !in 1..65535) {
                    port.error = getString(R.string.bad_port)
                    return@setOnClickListener
                }
                val useHttps = h ?: https.isChecked
                val same = n != null && n.host.equals(host, true) && n.port == portNum && n.https == useHttps
                val awayText = away.text.toString().trim()
                var awayHost = n?.awayHost.orEmpty()
                var awayPort = n?.awayPort ?: 443
                var awayHttps = n?.awayHttps ?: true
                var awayAuto = n?.awayAuto ?: true
                if (awayText.isEmpty()) {
                    if (!awayAuto) {
                        awayHost = ""
                        awayAuto = true
                    }
                } else {
                    val (ah, ap, aHttps) = Node.parseAddress(awayText)
                    val scheme = aHttps ?: true
                    val apNum = ap ?: if (scheme) 443 else 80
                    if (!Node.validHost(ah) || apNum !in 1..65535) {
                        away.error = getString(R.string.bad_away)
                        return@setOnClickListener
                    }
                    awayHost = ah
                    awayPort = apNum
                    awayHttps = scheme
                    awayAuto = false
                }
                NodeStore.put(
                    this,
                    Node(n?.id ?: UUID.randomUUID().toString(), name.text.toString().trim(), host, portNum, useHttps,
                        if (same) n!!.pin else "", awayHost, awayPort, awayHttps, awayAuto, false,
                        if (same) n!!.lanIp else "", false, if (same) n!!.lanPin else "", if (same) n!!.lhPin else ""),
                )
                dlg.dismiss()
                refresh()
            }
        }
        dlg.show()
    }

    private fun audioSettings() {
        val a = NodeStore.audio(this)
        val v = LayoutInflater.from(this).inflate(R.layout.dialog_audio, null)
        val app = v.findViewById<RadioButton>(R.id.mode_app)
        val page = v.findViewById<RadioButton>(R.id.mode_page)
        val buf = v.findViewById<SeekBar>(R.id.buffer)
        val bufText = v.findViewById<TextView>(R.id.buffer_text)
        val voice = v.findViewById<CheckBox>(R.id.voice_mic)
        val rxClean = v.findViewById<CheckBox>(R.id.rx_clean)
        val txClean = v.findViewById<CheckBox>(R.id.tx_clean)
        val boost = v.findViewById<SeekBar>(R.id.boost)
        val boostText = v.findViewById<TextView>(R.id.boost_text)
        boost.max = AudioSettings.MAX_BOOST_DB
        boost.progress = a.boostDb
        boostText.text = getString(R.string.boost_text, boost.progress)
        boost.setOnSeekBarChangeListener(object : SeekBar.OnSeekBarChangeListener {
            override fun onProgressChanged(sb: SeekBar, p: Int, user: Boolean) {
                boostText.text = getString(R.string.boost_text, p)
            }

            override fun onStartTrackingTouch(sb: SeekBar) = Unit
            override fun onStopTrackingTouch(sb: SeekBar) = Unit
        })
        voice.isChecked = a.voiceMic
        rxClean.isChecked = a.rxClean
        txClean.isChecked = a.txClean
        app.isChecked = a.app
        page.isChecked = !a.app
        val step = 50
        buf.max = (AudioSettings.MAX_BUFFER - AudioSettings.MIN_BUFFER) / step
        buf.progress = (a.bufferMs - AudioSettings.MIN_BUFFER) / step
        val ms = { AudioSettings.MIN_BUFFER + buf.progress * step }
        bufText.text = getString(R.string.rx_buffer, ms())
        buf.setOnSeekBarChangeListener(object : SeekBar.OnSeekBarChangeListener {
            override fun onProgressChanged(sb: SeekBar, p: Int, user: Boolean) {
                bufText.text = getString(R.string.rx_buffer, ms())
            }

            override fun onStartTrackingTouch(sb: SeekBar) = Unit
            override fun onStopTrackingTouch(sb: SeekBar) = Unit
        })
        AlertDialog.Builder(this)
            .setTitle(R.string.audio_settings)
            .setView(v)
            .setPositiveButton(R.string.save) { _, _ ->
                val b = AudioSettings(
                    if (app.isChecked) AudioSettings.APP else AudioSettings.PAGE, ms(), a.earpiece, voice.isChecked, boost.progress,
                    rxClean.isChecked, txClean.isChecked,
                )
                NodeStore.setAudio(this, b)
                if (!b.app) Listen.stop(this, "system", "format_changed")
                else Listen.nodeId?.let { id -> NodeStore.get(this, id)?.let { Listen.start(this, it, "system", "format_changed") } }
                Toast.makeText(this, R.string.audio_saved, Toast.LENGTH_LONG).show()
            }
            .setNegativeButton(R.string.cancel, null)
            .show()
    }

    private fun bluetoothInfo() {
        val v = LayoutInflater.from(this).inflate(R.layout.dialog_bluetooth, null)
        val update = { bindBluetooth(v) }
        bindBluetooth(v)
        val start = v.findViewById<CheckBox>(R.id.bt_auto_start)
        val stop = v.findViewById<CheckBox>(R.id.bt_auto_stop)
        val resume = v.findViewById<CheckBox>(R.id.bt_resume)
        val b = NodeStore.bluetooth(this)
        start.isChecked = b.autoStart
        stop.isChecked = b.autoStop
        resume.isChecked = b.resume
        val ptt = v.findViewById<CheckBox>(R.id.bt_headset_ptt)
        ptt.isChecked = b.headsetPtt
        val noPhoneMic = v.findViewById<CheckBox>(R.id.bt_no_phone_mic)
        noPhoneMic.isChecked = b.noPhoneMic
        resume.isEnabled = stop.isChecked
        stop.setOnCheckedChangeListener { _, on -> resume.isEnabled = on }
        AlertDialog.Builder(this)
            .setTitle(R.string.bluetooth_title)
            .setView(v)
            .setPositiveButton(R.string.save) { _, _ ->
                NodeStore.setBluetooth(this, BluetoothSettings(start.isChecked, stop.isChecked, stop.isChecked && resume.isChecked, ptt.isChecked, noPhoneMic.isChecked))
                if (ptt.isChecked && Build.VERSION.SDK_INT >= Build.VERSION_CODES.S &&
                    checkSelfPermission(Manifest.permission.BLUETOOTH_CONNECT) != PackageManager.PERMISSION_GRANTED
                ) {
                    requestPermissions(arrayOf(Manifest.permission.BLUETOOTH_CONNECT), REQ_HEADSET)
                }
            }
            .setNegativeButton(R.string.cancel, null)
            .setNeutralButton(R.string.button_test) { _, _ -> ButtonTest.show(this) }
            .setOnDismissListener { Bluetooth.listeners.remove(update) }
            .show()
        Bluetooth.listeners.add(update)
    }

    private fun bindBluetooth(v: View) {
        val am = getSystemService(AudioManager::class.java)
        val outs = Bluetooth.outputs(this)
        val first = outs.firstOrNull()
        val device = first?.productName?.toString()?.takeIf { it.isNotBlank() }
        v.findViewById<TextView>(R.id.bt_device).text = getString(R.string.bt_device, device ?: getString(R.string.bt_none))
        v.findViewById<TextView>(R.id.bt_profile).text = getString(
            R.string.bt_profile,
            first?.let { getString(Bluetooth.profileRes(it.type)) } ?: getString(R.string.bt_none),
        )
        v.findViewById<TextView>(R.id.bt_mic).text = getString(
            R.string.bt_mic,
            getString(if (Bluetooth.micAvailable(this)) R.string.bt_yes else R.string.bt_no),
        )
        val route = when {
            outs.isNotEmpty() -> R.string.bt_route_bt
            Bluetooth.wiredConnected(this) -> R.string.bt_route_wired
            NodeStore.audio(this).earpiece -> R.string.bt_route_earpiece
            else -> R.string.bt_route_speaker
        }
        v.findViewById<TextView>(R.id.bt_route).text = getString(R.string.bt_route, getString(route))
        val change = Bluetooth.last
        v.findViewById<TextView>(R.id.bt_last).text = if (change == null) {
            getString(R.string.bt_last_none)
        } else {
            getString(
                if (change.connected) R.string.bt_last_connected else R.string.bt_last_disconnected,
                change.name.ifBlank { getString(R.string.bt_none) },
                Bluetooth.time(change.at),
            )
        }
        v.findViewById<TextView>(R.id.bt_media).text = getString(
            R.string.bt_media, am.getStreamVolume(AudioManager.STREAM_MUSIC), am.getStreamMaxVolume(AudioManager.STREAM_MUSIC),
        )
        v.findViewById<TextView>(R.id.bt_call).text = getString(
            R.string.bt_call, am.getStreamVolume(AudioManager.STREAM_VOICE_CALL), am.getStreamMaxVolume(AudioManager.STREAM_VOICE_CALL),
        )
        v.findViewById<TextView>(R.id.bt_buttons).text = getString(R.string.bt_buttons)
    }

    companion object {
        private const val REQ_HEADSET = 72
        fun fitInsets(root: View) {
            if (Build.VERSION.SDK_INT < Build.VERSION_CODES.VANILLA_ICE_CREAM) return
            root.setOnApplyWindowInsetsListener { view, insets ->
                val bars = insets.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.displayCutout())
                val ime = insets.getInsets(WindowInsets.Type.ime())
                view.setPadding(bars.left, bars.top, bars.right, maxOf(bars.bottom, ime.bottom))
                WindowInsets.CONSUMED
            }
        }
    }
}
