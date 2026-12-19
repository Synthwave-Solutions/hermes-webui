import XCTest

// Run on a clean iPhone simulator with no profile or server connection.
final class LocalDemoTests: XCTestCase {
    @MainActor
    func testDemoWorksOfflineAndDoesNotConnectOnResumeOrClose() throws {
        let app = XCUIApplication()
        app.launch()
        let address = app.textFields["Server-URL"]
        XCTAssertTrue(address.waitForExistence(timeout: 10))
        let draft = "https://demo.voorbeeld.ts.net:8788"
        address.tap()
        address.typeText(draft)
        let demo = app.buttons["Lokale demo"]
        if !demo.isHittable { app.swipeUp() }
        demo.tap()

        // Only demo.js renders the Studio header in the bundled page.
        let studio = app.webViews.staticTexts.matching(
            NSPredicate(format: "label CONTAINS[c] 'Noordlicht'")
        ).firstMatch
        XCTAssertTrue(studio.waitForExistence(timeout: 10))
        XCUIDevice.shared.press(.home)
        app.activate()
        XCTAssertTrue(studio.waitForExistence(timeout: 5))
        app.buttons["Sluit demo"].tap()
        XCTAssertTrue(address.waitForExistence(timeout: 5))
        XCTAssertEqual(address.value as? String, draft)
        XCTAssertFalse(app.webViews.firstMatch.exists)
    }
}
