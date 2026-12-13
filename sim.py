import asyncio
from asyncua import Server

async def main():
    server = Server()
    await server.init()
    server.set_endpoint("opc.tcp://0.0.0.0:4840/freeopcua/server/")
    server.set_server_name("ShopFloor_PLC_Simulator")

    uri = "http://emden-mes-project.local"
    idx = await server.register_namespace(uri)
    objects = server.get_objects_node()
    line1 = await objects.add_object(idx, "AssemblyLine_01")

    # PLC -> MES Tags
    serial_tag = await line1.add_variable(idx, "CurrentSerialNumber", "NONE")
    station_tag = await line1.add_variable(idx, "CurrentStation", 0)
    status_tag = await line1.add_variable(idx, "TestResult", "NONE")
    trigger_tag = await line1.add_variable(idx, "ScanTrigger", 0)

    # MES -> PLC Interlock Feedback Tag (This was missing in the old sim.py!)
    feedback_tag = await line1.add_variable(idx, "InterlockFeedback", "WAITING")

    for tag in [serial_tag, station_tag, status_tag, trigger_tag, feedback_tag]:
        await tag.set_writable()

    print("OPC UA PLC Simulator running at opc.tcp://localhost:4840/freeopcua/server/")
    print("Waiting 5 seconds before starting production simulation...\n")

    async with server:
        await asyncio.sleep(5)

        production_events = [
            ("SN-1001", 1, "PASS"),
            ("SN-1001", 2, "PASS"),
            ("SN-1001", 3, "PASS"),
            ("SN-1002", 1, "PASS"),
            ("SN-1002", 2, "FAIL"),
            ("SN-1002", 3, "PASS"),
            ("SN-1003", 2, "PASS"),
        ]

        counter = 1
        for serial, station, result in production_events:
            await feedback_tag.write_value("WAITING")
            await serial_tag.write_value(serial)
            await station_tag.write_value(station)
            await status_tag.write_value(result)
            await trigger_tag.write_value(counter)

            print(f"[PLC Event #{counter}] Scanned {serial} @ Station {station} (Result: {result})")

            await asyncio.sleep(1.5)
            mes_reply = await feedback_tag.read_value()

            if mes_reply == "BLOCKED":
                print(f"   >>> [PLC ACTION] MES returned {mes_reply}! Locking Station {station} & rejecting {serial}.\n")
            elif mes_reply == "QUARANTINED":
                print(f"   >>> [PLC ACTION] MES returned {mes_reply}! Diverting {serial} to rework bin.\n")
            else:
                print(f"   >>> [PLC ACTION] MES returned {mes_reply}. Releasing {serial} to next step.\n")

            counter += 1
            await asyncio.sleep(2)

        print("Simulation batch complete. Press Ctrl+C to stop server.")
        while True:
            await asyncio.sleep(1)

if __name__ == "__main__":
    asyncio.run(main())
